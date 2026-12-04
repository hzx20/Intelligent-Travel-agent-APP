"""The editable trip lifecycle, ownership, concurrency and legacy conversion."""
import json
from uuid import uuid4
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.db import database
from app.db.models import AiPlan
from app.db.footprint_models import FootprintPhoto, TripFootprint
from app.db.reservation_models import TripReservation
from app.db.trip_models import Trip
from app.db.sharing_models import TripMember, TripShareLink


def account(c, name):
    assert c.post('/api/auth/register', json={'username': name, 'password': 'password1'}).status_code == 201
    token = c.post('/api/auth/login', json={'username': name, 'password': 'password1'}).json()['token']
    return {'Authorization': f'Bearer {token}'}


def test_trip_summary_pages_keep_counts_boundary_and_ownership(client):
    c, Session = client
    owner, other = account(c, 'summary_owner'), account(c, 'summary_other')
    assert c.get('/api/trips/summaries').status_code == 401
    trips = [c.post('/api/trips', headers=owner, json={'title': title, 'days': 2, 'start_date': '2026-12-20'}).json()
             for title in ('第一段行程', '第二段行程', '第三段行程')]
    trip = trips[2]
    path = f"/api/trips/{trip['id']}"
    with_item = c.post(f"{path}/days/{trip['days'][0]['id']}/items", headers=owner,
                       json={'version': trip['version'], 'name': '测量地点', 'note': '详细备注'}).json()
    current = c.post(f'{path}/places', headers=owner,
                     json={'version': with_item['version'], 'name': '待安排地点'}).json()
    private_trip = c.post('/api/trips', headers=other, json={'title': '其他账号', 'days': 1}).json()
    deleted = c.post('/api/trips', headers=owner, json={'title': '删除行程', 'days': 1}).json()
    assert c.post(f"/api/trips/{deleted['id']}/delete", headers=owner, json={'version': deleted['version']}).status_code == 204
    with Session.begin() as db:
        # Existing databases may have SQL timestamps without a fractional part.
        db.execute(text("UPDATE trips SET updated_at = '2026-12-04 09:00:00', date_mode = NULL"))

    summaries = '/api/trips/summaries'
    first = c.get(summaries, headers=owner, params={'limit': 1})
    assert first.status_code == 200, first.text
    assert first.headers['cache-control'] == 'no-store'
    page = first.json()
    assert [item['id'] for item in page['items']] == [trip['id']]
    item = page['items'][0]
    assert (item['day_count'], item['place_count'], item['version']) == (2, 2, current['version'])
    assert item['date_mode'] == 'specific' and item['can_delete'] is True
    assert {'days', 'places', 'walking_preferences'}.isdisjoint(item)
    assert c.post(f'{path}/delete', headers=owner, json={'version': item['version']}).status_code == 204
    second = c.get(summaries, headers=owner, params={'limit': 2, 'cursor': page['next_cursor']}).json()
    assert [item['id'] for item in second['items']] == [trips[1]['id'], trips[0]['id']]
    assert second['next_cursor'] is None
    assert [item['id'] for item in c.get(summaries, headers=other).json()['items']] == [private_trip['id']]
    assert c.get(summaries, headers=owner, params={'limit': 51}).status_code == 422
    assert c.get(summaries, headers=owner, params={'cursor': '2026-12-04|99999999999999999999999'}).status_code == 422
    legacy = c.get('/api/trips', headers=owner).json()
    assert [item['id'] for item in legacy['items']] == [trips[1]['id'], trips[0]['id']]
    assert isinstance(legacy['items'][0]['days'], list)


def test_init_db_adds_trip_summary_index_to_existing_database(client, monkeypatch, tmp_path):
    _, Session = client
    engine = Session.kw['bind']
    monkeypatch.setattr(database, 'engine', engine)
    monkeypatch.setattr(database, 'DATA_DIR', tmp_path)
    with engine.begin() as conn:
        conn.execute(text('DROP INDEX ix_trips_user_updated_id'))
    database.init_db()
    database.init_db()
    with engine.connect() as conn:
        columns = [row.name for row in conn.execute(text('PRAGMA index_info(ix_trips_user_updated_id)'))]
    assert columns == ['user_id', 'updated_at', 'id']


def test_owner_deletes_trip_and_old_links_and_requests_cannot_revive_it(client):
    c, Session = client
    owner, editor = account(c, 'delete_owner'), account(c, 'delete_editor')
    request = {'request_id': str(uuid4()), 'title': '删除测试'}
    trip = c.post('/api/trips/create', headers=owner, json=request).json()
    tid, day = trip['id'], trip['days'][0]['id']
    path = f'/api/trips/{tid}'
    trip = c.post(f'{path}/days/{day}/items', headers=owner, json={'version': 1, 'name': '测试地点'}).json()
    item_id = trip['days'][0]['items'][0]['id']
    editor_id = c.get('/api/auth/me', headers=editor).json()['id']
    with Session() as db:
        db.add(TripMember(trip_id=tid, user_id=editor_id, role='editor', joined_at=datetime.now(timezone.utc)))
        db.add(TripShareLink(trip_id=tid, token_hash='a' * 64, mode='view',
                             created_at=datetime.now(timezone.utc), expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        db.commit()
    assert c.post('/api/trip-sharing/view', json={'token': 'legacy-view'}).status_code == 404
    assert c.post('/api/trip-sharing/accept', headers=editor, json={'token': 'legacy-invite'}).status_code == 404
    assert c.post(f'{path}/sharing/links', headers=owner, json={'mode': 'view'}).status_code == 404
    assert c.get('/api/trips', headers=editor).json()['items'] == []
    assert c.get(path, headers=editor).status_code == 404
    assert c.patch(path, headers=editor, json={'version': trip['version'], 'title': '同行修改'}).status_code == 404
    assert c.get('/api/trips', headers=owner).json()['items'][0]['can_delete'] is True
    with Session() as db:
        assert db.query(TripMember).filter_by(trip_id=tid, user_id=editor_id).count() == 1
        assert db.query(TripShareLink).filter_by(trip_id=tid).count() == 1
    version = {'version': trip['version']}
    assert c.post(f'{path}/delete', headers=editor, json=version).status_code == 404
    assert c.post(f'{path}/delete', headers=owner, json={'version': 1}).status_code == 409
    with Session() as db:
        row = db.get(Trip, tid)
        db.add(TripReservation(trip_id=tid, kind='other', title='订单', status='planned'))
        foot = TripFootprint(user_id=row.user_id, trip_id=tid, day_number=1, item_id=item_id,
                             place_name='测试地点', photos=[FootprintPhoto(data=b'fixture')])
        db.add(foot)
        db.commit()
    assert c.post(f'{path}/delete', headers=owner, json=version).status_code == 204
    assert c.post(f'{path}/delete', headers=owner, json=version).status_code == 204
    for auth in (editor, owner):
        assert c.get('/api/trips', headers=auth).json()['items'] == []
        assert c.get(path, headers=auth).status_code == 404
    assert c.post('/api/trip-sharing/view', json={'token': 'legacy-view'}).status_code == 404
    assert c.post('/api/trip-sharing/accept', headers=editor, json={'token': 'legacy-invite'}).status_code == 404
    assert c.post(f'{path}/sharing/links', headers=owner, json={'mode': 'view'}).status_code == 404
    assert c.post('/api/trips/create', headers=owner, json=request).status_code == 410
    with Session() as db:
        row = db.get(Trip, tid)
        assert row.title == '' and not row.days and not row.places
        assert all(db.query(model).count() == 0 for model in (TripReservation, TripFootprint, FootprintPhoto, TripMember, TripShareLink))


def test_trip_edit_move_and_conflict(client):
    c, _ = client
    a, b = account(c, 'trip_a'), account(c, 'trip_b')
    assert c.get('/api/trips').status_code == 401
    response = c.post('/api/trips', headers=a, json={'title': '杭州之旅', 'destination': '杭州', 'days': 2})
    assert response.status_code == 201
    trip = response.json()
    trip_id, first, second = trip['id'], trip['days'][0]['id'], trip['days'][1]['id']
    assert len(trip['days']) == 2
    assert c.get(f'/api/trips/{trip_id}', headers=b).status_code == 404
    url = f'/api/trips/{trip_id}/days/{first}/items'
    response = c.post(url, headers=a, json={'version': 1, 'name': '西湖', 'lng': 120.14, 'lat': 30.25})
    assert response.status_code == 201
    trip = response.json()
    item_id = trip['days'][0]['items'][0]['id']
    assert trip['version'] == 2
    assert c.post(url, headers=a, json={'version': 1, 'name': '旧页面的修改'}).status_code == 409
    assert c.post(f'/api/trips/{trip_id}/items/{item_id}/move', headers=b,
                  json={'version': 2, 'day_id': second, 'index': 0}).status_code == 404
    moved = c.post(f'/api/trips/{trip_id}/items/{item_id}/move', headers=a,
                   json={'version': 2, 'day_id': second, 'index': 0}).json()
    assert moved['days'][0]['items'] == []
    assert moved['days'][1]['items'][0]['name'] == '西湖'
    removed = c.post(f'/api/trips/{trip_id}/items/{item_id}/delete', headers=a,
                     json={'version': 3}).json()
    assert removed['version'] == 4 and removed['days'][1]['items'] == []
    assert c.get(f'/api/trips/{trip_id}', headers=a).json() == removed


def test_import_is_explicit_and_preserves_original(client):
    c, Session = client
    a, b = account(c, 'owner_a'), account(c, 'owner_b')
    uid = c.get('/api/auth/me', headers=a).json()['id']
    raw = {'title': '杭州两日', 'days': [{'theme': '湖边',
           'spots': [{'name': '西湖', 'time': '09:00', 'lng': 120.14, 'lat': 30.25}],
           'items': [{'poi': '西湖', 'time': '09:00'}, {'activity': '午休', 'time': '13:00'}]},
           {'spots': [{'name': '灵隐寺'}]}]}
    with Session() as db:
        plan = AiPlan(user_id=uid, session_id='old', status='completed',
                      intent_json='{"destination":"杭州"}', result_json=json.dumps(raw, ensure_ascii=False))
        db.add(plan)
        db.commit()
        plan_id = plan.id
    path = f'/api/trips/from-plan/{plan_id}'
    assert c.post(path, headers=b).status_code == 404
    response = c.post(path, headers=a)
    assert response.status_code == 201
    trip = response.json()
    assert trip['destination'] == '杭州' and trip['source_plan_id'] == plan_id
    assert [item['name'] for item in trip['days'][0]['items']] == ['西湖', '午休']
    assert c.post(path, headers=a).status_code == 409
    with Session() as db:
        assert json.loads(db.get(AiPlan, plan_id).result_json) == raw


def test_pending_places_and_validation(client):
    c, _ = client
    a = account(c, 'places_a')
    trip = c.post('/api/trips', headers=a, json={'title': '周末', 'days': 1}).json()
    path = f"/api/trips/{trip['id']}/places"
    assert c.post(path, headers=a, json={'version': 1, 'name': '公园', 'lng': 120}).status_code == 422
    trip = c.post(path, headers=a, json={'version': 1, 'name': '公园', 'amap_id': 'poi-1', 'source': '景点库'}).json()
    assert trip['places'][0]['name'] == '公园' and trip['version'] == 2
    assert c.post(path, headers=a, json={'version': 2, 'name': '公园', 'amap_id': 'poi-1'}).status_code == 409
    place_id, day_id = trip['places'][0]['id'], trip['days'][0]['id']
    scheduled = c.post(f"{path}/{place_id}/schedule", headers=a,
                       json={'version': 2, 'day_id': day_id})
    assert scheduled.status_code == 200
    trip = scheduled.json()
    assert trip['places'] == [] and trip['days'][0]['items'][0]['amap_id'] == 'poi-1'
    assert trip['days'][0]['items'][0]['source'] == '景点库'
    assert trip['version'] == 3
    assert c.post(f"{path}/{place_id}/schedule", headers=a,
                  json={'version': 3, 'day_id': day_id}).status_code == 404


def test_edit_day_theme_with_permissions_and_versions(client):
    c, Session = client
    owner, other = account(c, 'day_theme_owner'), account(c, 'day_theme_other')
    trip = c.post('/api/trips', headers=owner, json={'title':'旅行', 'days':2}).json()
    tid, day = trip['id'], trip['days'][1]['id']
    path = f'/api/trips/{tid}/days/{day}'
    data = {'version':trip['version'], 'theme':' 西湖慢游 '}
    assert c.patch(path, headers=other, json=data).status_code == 404
    assert c.patch(path, headers=owner, json={**data, 'theme':'x'*101}).status_code == 422
    response = c.patch(path, headers=owner, json=data)
    assert response.status_code == 200
    changed = response.json()
    assert changed['days'][1]['theme'] == '西湖慢游'
    assert c.patch(path, headers=owner, json=data).status_code == 409
    assert c.post(f'{path}/remove', headers=owner, json={'version':changed['version']}).status_code == 409
    other_id = c.get('/api/auth/me', headers=other).json()['id']
    with Session() as db:
        db.add(TripMember(trip_id=tid, user_id=other_id, role='editor', joined_at=datetime.now(timezone.utc)))
        db.commit()
    assert c.get(f'/api/trips/{tid}', headers=other).status_code == 404
    assert c.patch(path, headers=other, json={'version':changed['version'], 'theme':''}).status_code == 404
    response = c.patch(path, headers=owner, json={'version':changed['version'], 'theme':''})
    assert response.status_code == 200 and response.json()['days'][1]['theme'] == ''
    assert c.post(f'{path}/remove', headers=owner, json={'version':response.json()['version']}).status_code == 200
