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


def test_copied_featured_route_can_recover_weather_cities_from_place_profiles(client):
    c, _ = client
    trip = c.get('/api/featured-trips/qinghai-xining-3').json()
    cities = []
    for day in trip['days']:
        for item in day['items']:
            profile = c.get('/api/featured-places/profile', params={
                'destination': trip['destination'], 'name': item['name'],
            }).json()['profile']
            assert profile is not None
            assert profile['weather_city'] == item['weather_city']
            if profile['weather_city'] not in cities:
                cities.append(profile['weather_city'])
    assert cities == trip['weather_cities']
    assert c.get('/api/featured-places/profile', params={
        'destination': '青海省', 'name': '自定义地点',
    }).json()['profile'] is None


def test_destination_forecast_is_available_to_guests_and_uses_requested_city(client, monkeypatch):
    from app.routers import catalog

    c, _ = client
    queried = []

    def forecast(city):
        queried.append(city)
        return {'ok': True, 'city': city, 'today': '2026-12-02', 'casts': []}

    monkeypatch.setattr(catalog, 'short_forecast', forecast)
    response = c.get('/api/destinations/weather', params={'city': ' 哈尔滨 '})
    assert response.status_code == 200
    assert response.json()['city'] == '哈尔滨'
    assert queried == ['哈尔滨']
    assert response.headers['cache-control'] == 'no-store'
    assert c.get('/api/destinations/weather', params={'city': '  '}).status_code == 422


def test_weather_selects_current_three_days_even_when_supplier_report_is_cached(monkeypatch):
    from datetime import datetime
    from app.services import featured_weather

    class Clock:
        day = 2

        @classmethod
        def now(cls, tz):
            return datetime(2026, 12, cls.day, tzinfo=tz)

    report = {'ok': True, 'city': '北京', 'casts': [
        {'date': f'2026-12-0{day}', 'day': '晴'} for day in range(2, 6)
    ]}
    monkeypatch.setattr(featured_weather, 'datetime', Clock)
    monkeypatch.setattr(featured_weather, '_load_city', lambda city: report)
    assert [d['date'] for d in featured_weather.short_forecast('哈尔滨')['casts']] == [
        '2026-12-02', '2026-12-03', '2026-12-04'
    ]
    assert featured_weather.short_forecast('北京·朝阳区')['place_name'] == '北京'
    Clock.day = 3
    assert [d['date'] for d in featured_weather.short_forecast('哈尔滨')['casts']] == [
        '2026-12-03', '2026-12-04', '2026-12-05'
    ]


def test_destination_weather_limits_public_peer_without_blocking_proxy_users(client, monkeypatch):
    from app.routers import catalog

    c, _ = client
    monkeypatch.setattr(catalog, 'short_forecast', lambda city: {'ok': False, 'city': city, 'casts': []})
    monkeypatch.setattr(catalog, '_shared_peer', lambda peer: False)
    catalog._weather_peers.clear()
    try:
        for _ in range(30):
            assert c.get('/api/destinations/weather', params={'city': '杭州'}).status_code == 200
        assert c.get('/api/destinations/weather', params={'city': '杭州'}).status_code == 429
        monkeypatch.setattr(catalog, '_shared_peer', lambda peer: True)
        assert c.get('/api/destinations/weather', params={'city': '杭州'}).status_code == 200
    finally:
        catalog._weather_peers.clear()
