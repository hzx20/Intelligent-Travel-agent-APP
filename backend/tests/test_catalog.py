"""Public catalog contract and consistency between cards and detail."""
from app.db.models import Spot


def test_destination_suggestions_include_province_city_and_existing_district(client):
    c, session = client
    with session() as db:
        db.add(Spot(name='测试地点', city='杭州', district='西湖区', tags='', is_free=True, amap_id='test-catalog'))
        db.commit()
    assert {'name': '青海省', 'region': '中国青海省'} in c.get('/api/destinations/suggest', params={'q': '青海'}).json()['items']
    assert any(x['name'] == '杭州市' for x in c.get('/api/destinations/suggest', params={'q': '杭州'}).json()['items'])
    assert any(x['name'] == '西湖区' for x in c.get('/api/destinations/suggest', params={'q': '西湖'}).json()['items'])
    assert c.get('/api/destinations/suggest').json() == {'items': []}


def test_featured_cards_and_details_share_counts(client):
    c, _ = client
    all_cards = c.get('/api/featured-trips').json()['items']
    assert len(all_cards) >= 4
    assert len(c.get('/api/featured-trips', params={'destination': '青海省'}).json()['items']) == 2
    assert c.get('/api/featured-trips', params={'destination': '巴黎'}).json()['items'] == []
    for card in all_cards:
        detail = c.get('/api/featured-trips/' + card['id']).json()
        assert card['day_count'] == len(detail['days'])
        assert card['place_count'] == sum(len(d['items']) for d in detail['days'])
        assert all(card[k] == detail[k] for k in card)
    assert c.get('/api/featured-trips/no-such-trip').status_code == 404
