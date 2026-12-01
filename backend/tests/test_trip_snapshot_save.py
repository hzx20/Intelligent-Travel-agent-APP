from copy import deepcopy
from test_trips import account


def test_snapshot_create_retry_and_append_are_atomic(client):
    c, _ = client
    headers = account(c, 'snapshot_owner')
    body = {'request_id': '55d61a0b-339f-4e45-923d-b6a0b670a371', 'snapshot': {
        'title': '青海', 'destination': '青海', 'cover_url': 'https://example.com/cover.jpg',
        'days': [{'theme': '湖', 'items': [{'name': '青海湖', 'note': '早去', 'lng': 100.2, 'lat': 36.9}]}],
        'places': [{'name': '茶卡'}]}}
    path = '/api/trips/snapshot-save'
    result = c.post(path, headers=headers, json=body)
    assert result.status_code == 200, result.text
    trip = result.json()
    assert trip['cover_url'] == body['snapshot']['cover_url']
    assert trip['days'][0]['items'][0]['note'] == '早去'
    assert c.post(path, headers=headers, json=body).json()['id'] == trip['id']
    changed = deepcopy(body); changed['snapshot']['title'] = '其他'
    assert c.post(path, headers=headers, json=changed).status_code == 409
    assert len(c.get('/api/trips', headers=headers).json()['items']) == 1
    append = deepcopy(body)
    append.update(request_id='c9493906-853c-45ef-89df-a95a53a02cf2', target_id=trip['id'], version=trip['version'])
    appended = c.post(path, headers=headers, json=append)
    assert appended.status_code == 200, appended.text
    assert len(appended.json()['days']) == 2
    assert len(c.post(path, headers=headers, json=append).json()['days']) == 2
    stale = deepcopy(append); stale['request_id'] = '5957a87b-7478-4dfa-97a0-321630457853'
    assert c.post(path, headers=headers, json=stale).status_code == 409
    assert len(c.get(f"/api/trips/{trip['id']}", headers=headers).json()['days']) == 2
