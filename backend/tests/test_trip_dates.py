"""Date changes preserve itinerary content and respect flexible windows."""
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

from test_trips import account


def test_dates_are_atomic_and_enforce_window_for_all_day_additions(client):
    c, _ = client
    auth = account(c, 'dates_owner')
    trip = c.post('/api/trips', headers=auth, json={'title': '旅行', 'days': 5, 'start_date': '2026-12-01'}).json()
    path = f"/api/trips/{trip['id']}"
    day_four = trip['days'][3]['id']
    trip = c.post(f'{path}/days/{day_four}/items', headers=auth,
                  json={'version': trip['version'], 'name': '公园', 'start_time': '15:00'}).json()
    request = {'version': trip['version'], 'date_mode': 'flexible', 'start_date': None,
               'flexible_kind': 'range', 'flexible_start': '2026-12-20',
               'flexible_end': '2026-12-22', 'day_count': 3}
    blocked = c.patch(f'{path}/dates', headers=auth, json=request)
    assert blocked.status_code == 409 and '第 4 天' in blocked.json()['detail']
    assert c.get(path, headers=auth).json() == trip
    too_short = {**request, 'flexible_end': '2026-12-21'}
    assert c.patch(f'{path}/dates', headers=auth, json=too_short).status_code == 422
    assert c.get(path, headers=auth).json() == trip
    request.update(flexible_end='2026-12-24', day_count=5)
    trip = c.patch(f'{path}/dates', headers=auth, json=request).json()
    assert trip['start_date'] is None and trip['date_mode'] == 'flexible'
    assert trip['flexible_start'] == '2026-12-20' and trip['days'][3]['items'][0]['start_time'] == '15:00'
    assert c.patch(f'{path}/dates', headers=auth, json=request).status_code == 409
    assert c.post(f'{path}/days', headers=auth, json={'version': trip['version']}).status_code == 422
    snapshot = {'title': '补充', 'days': [{'theme': '', 'items': []}], 'places': []}
    append = {'request_id': str(uuid4()), 'target_id': trip['id'],
              'version': trip['version'], 'snapshot': snapshot}
    assert c.post('/api/trips/snapshot-save', headers=auth, json=append).status_code == 422
    assert c.get(path, headers=auth).json() == trip
    updated = c.patch(path, headers=auth, json={'version': trip['version'], 'start_date': '2027-01-01'}).json()
    assert updated['date_mode'] == 'specific' and updated['flexible_start'] is None


def test_guest_copy_preserves_flexible_dates_and_validates_capacity(client):
    c, _ = client
    auth = account(c, 'dates_guest')
    trip = {'id': 'guest-dates', 'version': 1, 'title': '旅行', 'destination': '哈尔滨',
            'date_mode': 'flexible', 'start_date': None, 'flexible_kind': 'week',
            'flexible_start': '2026-12-20', 'flexible_end': '2026-12-22',
            'days': [{'day_number': n, 'theme': '', 'items': []} for n in range(1, 4)], 'places': []}
    body = {'guest_id': trip['id'], 'guest_version': trip['version'], 'trip': trip}
    copied = c.post('/api/trips/import-guest', headers=auth, json=body)
    assert copied.status_code == 200, copied.text
    result = copied.json()['trip']
    assert result['date_mode'] == 'flexible' and result['flexible_kind'] == 'week'
    assert result['flexible_start'] == '2026-12-20' and result['flexible_end'] == '2026-12-22'
    assert c.post('/api/trips/import-guest', headers=auth, json=body).json()['already_imported']
    del body['trip']['date_mode']
    assert c.post('/api/trips/import-guest', headers=auth, json=body).json()['already_imported']


def test_snapshot_retry_accepts_equivalent_inferred_mode(client):
    c, _ = client
    auth = account(c, 'dates_snapshot')
    snapshot = {'title': '旅行', 'start_date': None, 'date_mode': 'flexible',
                'flexible_kind': 'range', 'flexible_start': '2026-12-20',
                'flexible_end': '2026-12-22',
                'days': [{'theme': '', 'items': []}], 'places': []}
    body = {'request_id': str(uuid4()), 'snapshot': snapshot}
    first = c.post('/api/trips/snapshot-save', headers=auth, json=body)
    assert first.status_code == 200, first.text
    del snapshot['date_mode']
    again = c.post('/api/trips/snapshot-save', headers=auth, json=body)
    assert again.status_code == 200 and again.json()['id'] == first.json()['id']


def test_concurrent_date_edits_cannot_both_overwrite_the_same_version(client):
    c, _ = client
    auth = account(c, 'dates_concurrent')
    trip = c.post('/api/trips', headers=auth, json={'title': '旅行', 'days': 2}).json()
    path = f"/api/trips/{trip['id']}/dates"

    def change(start):
        return c.patch(path, headers=auth, json={
            'version': trip['version'], 'date_mode': 'specific',
            'start_date': start, 'day_count': 2,
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(change, ['2026-12-01', '2026-12-05']))
    assert sorted(response.status_code for response in responses) == [200, 409]
    saved = c.get(f"/api/trips/{trip['id']}", headers=auth).json()
    assert saved['start_date'] == next(response.json()['start_date'] for response in responses if response.status_code == 200)
    assert len(saved['days']) == 2 and saved['version'] == trip['version'] + 1
