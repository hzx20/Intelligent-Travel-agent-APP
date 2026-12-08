import httpx
import pytest

from app.services import note_import, wikivoyage
from app.services.supplier_http import SupplierError


def test_days_are_preserved_and_place_list_is_unplanned():
    result = note_import.preview('西湖、灵隐寺')
    assert not result['days']
    assert [p['name'] for p in result['unscheduled']] == ['西湖', '灵隐寺']
    result = note_import.preview('第1天：西湖 → 灵隐寺\n第2天：河坊街 → 西溪湿地')
    assert [d['day_number'] for d in result['days']] == [1, 2]
    assert [[p['name'] for p in d['items']] for d in result['days']] == [
        ['西湖', '灵隐寺'], ['河坊街', '西溪湿地']]


@pytest.mark.parametrize(
    ('text', 'times'),
    [
        ('9:00 西湖 → 10:30 灵隐寺', ['09:00', '10:30']),
        ('9:00西湖→10:30灵隐寺', ['09:00', '10:30']),
        ('9：00西湖→10：30灵隐寺', ['09:00', '10:30']),
        ('西湖 9:00 → 灵隐寺 10:30', ['09:00', '10:30']),
        ('00:00西湖→23:59灵隐寺', ['00:00', '23:59']),
    ],
)
def test_import_times_can_be_saved(text, times):
    from app.routers.trips import ItemData
    result = note_import.preview(f'第1天：{text}')
    items = result['days'][0]['items']
    assert [item['name'] for item in items] == ['西湖', '灵隐寺']
    assert [item['time'] for item in items] == times
    for item in items:
        ItemData.model_validate({'name': item['name'], 'start_time': item['time']})


@pytest.mark.parametrize('text', [
    '24:00西湖', '9:60西湖', '9:000西湖', '109:00西湖',
    '停留 1:20 西湖', '1:20分钟 西湖', '1:20 min 西湖', '0:45:30 西湖', '9:00.5 西湖',
    '798艺术区', '12:30号展厅', 'B-12:30 展厅', '编号 12:30 展厅', '展厅12:30',
    'https://xhslink.com/o/abc?t=9:00 西湖',
])
def test_non_clock_numbers_are_not_removed(text):
    assert note_import._take_time(text) == (text, '')


def test_time_outside_a_url_is_still_recognized():
    link = 'https://xhslink.com/o/abc?t=9:00'
    name, time = note_import._take_time(f'{link} 13:30 西湖')
    assert name.split() == [link, '西湖']
    assert time == '13:30'


def test_public_short_link_redirect_and_note_metadata():
    def response(request):
        if request.url.host == 'xhslink.com':
            return httpx.Response(302, headers={'location': 'https://www.xiaohongshu.com/explore/123456789012345678901234?xsec_token=abc'})
        return httpx.Response(200, text='<meta property="og:title" content="杭州两日">'
                              '<meta property="og:description" content="第1天：西湖→灵隐寺">')
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        title, body, url = note_import._xhs_fetch('https://xhslink.com/o/abc', client)
    assert title == '杭州两日'
    assert url.endswith('xsec_token=abc')
    assert note_import.extract_text(body)[0][0]['items'][0]['name'] == '西湖'


def test_redirect_to_other_hosts_and_login_are_rejected():
    requests = []
    def redirect(request):
        requests.append(str(request.url))
        return httpx.Response(302, headers={'location': 'http://127.0.0.1/admin'})
    with httpx.Client(transport=httpx.MockTransport(redirect)) as client:
        with pytest.raises(SupplierError):
            note_import._xhs_fetch('https://xhslink.com/abc', client)
    assert len(requests) == 1
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(403))) as client:
        with pytest.raises(SupplierError, match='登录'):
            note_import._xhs_fetch('https://xhslink.com/abc', client)
    for url in ('https://xiaohongshu.com.evil.test/explore/1234567890123456',
                'https://user@xiaohongshu.com/explore/1234567890123456',
                'https://www.xiaohongshu.com:8443/explore/1234567890123456'):
        with pytest.raises(SupplierError):
            note_import._safe_xhs_url(url)


def test_wikivoyage_reuses_existing_reader(monkeypatch):
    monkeypatch.setattr(wikivoyage, 'fetch_guide', lambda title: wikivoyage.PublicGuide(title, 123, ('西湖', '灵隐寺')))
    result = note_import.preview('https://zh.wikivoyage.org/wiki/杭州')
    assert result['source_url'].endswith('oldid=123')
    assert result['license_url'] == wikivoyage.LICENSE_URL
    assert [p['name'] for p in result['unscheduled']] == ['西湖', '灵隐寺']


def test_public_preview_endpoint():
    from types import SimpleNamespace
    from fastapi import Response
    from starlette.routing import Match
    from app.main import app
    from app.routers.trip_imports import NotePreviewIn, note_preview
    scope = {'type': 'http', 'path': '/api/trips/note-import/preview', 'method': 'POST', 'root_path': ''}
    route = next(route for route in app.routes if route.matches(scope)[0] == Match.FULL)
    if hasattr(route, 'original_router'):
        route = next(child for child in route.original_router.routes if child.matches(scope)[0] == Match.FULL)
    assert route.endpoint is note_preview
    response = Response()
    result = note_preview(NotePreviewIn(input='第1天：西湖→灵隐寺'),
                          SimpleNamespace(client=SimpleNamespace(host='test')), response)
    assert result['days'][0]['items'][0]['name'] == '西湖'
    assert response.headers['cache-control'] == 'no-store'
