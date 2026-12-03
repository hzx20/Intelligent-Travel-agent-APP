import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from app.db.models import AiPlan
from app.db.sharing_models import TripMember, TripShareLink
from app.services.trip_budget import from_plan
from test_trips import account


def test_travel_conversion_retains_reference_but_never_seeds_quotes(client):
    c, sessions = client
    owner = account(c, 'budget_review_owner')
    other = account(c, 'budget_review_other')
    with sessions() as db:
        owner_id = c.get('/api/auth/me', headers=owner).json()['id']
        original = json.dumps({'days':[{}],
            'budget_summary':{'总计':0},
            'budget_validation':{'summary_checked':True,'calculation_basis':'items_and_additions_v1',
                                 'unpriced_items':14,'unlisted_categories':['住宿']}})
        plan = AiPlan(user_id=owner_id, session_id='budget-review', status='completed',
                      intent_json='{"budget":3000,"dates":"2026-11-21","destination":"杭州"}', result_json=original)
        db.add(plan)
        db.commit()
        plan_id, identity = plan.id, {'version':plan.version, 'revision':plan.revision}
    conversion = f'/api/trips/from-plan/{plan_id}/convert'
    response = c.post(conversion, headers=owner, json=identity)
    assert response.status_code == 201, response.text
    trip = response.json()['trip']
    other_id = c.get('/api/auth/me', headers=other).json()['id']
    token = 'b' * 43
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with sessions() as db:
        db.add(TripMember(trip_id=trip['id'], user_id=other_id, role='editor', joined_at=now))
        db.add(TripShareLink(trip_id=trip['id'], mode='view', token_hash=sha256(token.encode()).hexdigest(),
                             created_at=now, expires_at=now + timedelta(days=1)))
        db.commit()
    reference = {'limit_minor':300000,'subtotal_minor':0,'unpriced_items':14,'unlisted_categories':['住宿']}
    assert trip['budget_review'] == {'reference':reference}
    root = f"/api/trips/{trip['id']}"
    url = root + '/budget-review'
    entries = {
        'lodging':{'status':'quoted','amount_minor':320025,'source':'合成测试 两晚三人含税','checked_on':'2026-11-18'},
        'admission':{'status':'quoted','amount_minor':0,'source':'现场标价：基本参观免费','checked_on':'2026-11-18'},
        'intercity_transport':{'status':'excluded','source':'往返铁路单独预算'},
    }
    payload = {'version':trip['version'], 'checklist':{'limit_minor':300000,'entries':entries}}
    assert c.patch(url, headers=other, json=payload).status_code == 404
    result = c.patch(url, headers=owner, json=payload)
    assert result.status_code == 200 and result.headers['Cache-Control'] == 'private, no-store'
    current = result.json()
    assert current['budget_review']['reference'] == reference
    assert current['budget_review']['checklist']['entries']['admission']['amount_minor'] == 0
    assert current['budget_review']['checklist']['entries']['lodging']['amount_minor'] == 320025
    assert current['budget_review']['checklist_scope'] == {'start_date':'2026-11-21','destination':'杭州','days':1}
    assert c.patch(url, headers=owner, json=payload).status_code == 409
    assert c.get(root, headers=owner).json() == current
    assert c.get(root, headers=other).status_code == 404
    assert 'budget_review' not in c.get('/api/trips', headers=owner).json()['items'][0]
    assert c.get(root+'/expenses', headers=owner).json() == {'items':[],'totals':{}}
    public = c.post('/api/trip-sharing/view', json={'token': token})
    assert public.status_code == 404 and '合成测试' not in public.text
    shifted = c.patch(root, headers=owner, json={'version':current['version'],'start_date':'2026-11-22'}).json()
    assert shifted['budget_review'] == current['budget_review']
    assert c.post(conversion, headers=owner, json=identity).json()['trip'] == shifted
    with sessions() as db:
        assert db.get(AiPlan, plan_id).result_json == original


def test_untrustworthy_summary_or_incomplete_manual_source_does_not_become_a_quote(client):
    assert from_plan({'budget':'3000'}, {'budget_summary':{'总计':0}, 'budget_validation':{
        'summary_checked':True,'calculation_basis':'legacy'}}) == {'reference':{'limit_minor':300000}}
    assert from_plan({'budget':True}, {}) == {}
    c, _ = client
    owner = account(c, 'budget_invalid_owner')
    trip = c.post('/api/trips', headers=owner, json={'title':'费用测试'}).json()
    url = f"/api/trips/{trip['id']}/budget-review"
    for row in (
        {'status':'quoted','amount_minor':0,'source':'官网','checked_on':None},
        {'status':'quoted','amount_minor':0,'source':' ','checked_on':'2026-11-18'},
        {'status':'quoted','amount_minor':True,'source':'官网','checked_on':'2026-11-18'},
        {'status':'excluded','amount_minor':100,'source':'原因'},
    ):
        result = c.patch(url, headers=owner, json={'version':1,'checklist':{'limit_minor':300000,'entries':{'lodging':row}}})
        assert result.status_code == 422
    assert c.get(f"/api/trips/{trip['id']}", headers=owner).json() == trip
