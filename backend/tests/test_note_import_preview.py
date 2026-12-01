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


def test_single_digit_hour_can_be_saved():
    from app.routers.trips import ItemData
    result = note_import.preview('第1天：9:00 西湖 → 10:30 灵隐寺')
    items = result['days'][0]['items']
    assert [item['time'] for item in items] == ['09:00', '10:30']
    for item in items:
        ItemData.model_validate({'name': item['name'], 'start_time': item['time']})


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
