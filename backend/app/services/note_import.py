"""Preview user-supplied public travel notes without creating a trip.

Only two explicitly allowed suppliers can be fetched. Redirects are checked at
every hop and response size is bounded; arbitrary user URLs are never fetched.
"""
import html
import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from app.services import wikivoyage
from app.services.supplier_http import SupplierError

URL = re.compile(r'https?://[^\s<>"\'，。！？）】]+', re.I)
DAY = re.compile(r'(?i)(?:第\s*([一二三四五六七八九十\d]{1,3})\s*天|\bday\s*(\d{1,2})\b|\bd\s*(\d{1,2})\b)')
TIME = re.compile(
    r'(?<![\w:：/])(?<!\w[.-])([01]?[0-9]|2[0-3])[:：]([0-5][0-9])(?![\d:：/]|[.+-]\d)'
)
TIME_UNIT = re.compile(
    r'\s*(?:小时|分钟|毫秒|秒|号|楼|层|室|栋|分(?=\s|$)|(?:hours?|hrs?|h|minutes?|mins?|seconds?|secs?|s)\b)',
    re.I,
)
TIME_LABEL = re.compile(r'(?:编号|序号|房号|门牌(?:号)?|车次|时长|耗时|用时|历时|停留)\s*[:：]?\s*$')
CN_NUM = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
SHORT_HOSTS = {'xhslink.com', 'www.xhslink.com', 'xhslink.cn', 'www.xhslink.cn'}
HOSTS = SHORT_HOSTS | {'xiaohongshu.com', 'www.xiaohongshu.com'}


def _safe_xhs_url(value):
    try:
        p = urlsplit(value)
        if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
            raise ValueError
        if p.hostname in SHORT_HOSTS:
            valid = re.fullmatch(r'/[A-Za-z0-9/_-]{1,120}/?', p.path)
        else:
            valid = re.fullmatch(r'/(?:explore|discovery/item)/[A-Za-z0-9]{16,32}/?', p.path)
        if not valid or len(value) > 2048:
            raise ValueError
        return value
    except (ValueError, TypeError):
        raise SupplierError('请粘贴有效的小红书公开笔记链接', 422) from None


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = {}

    def handle_starttag(self, tag, attrs):
        if tag.lower() == 'meta':
            values = dict(attrs)
            key = (values.get('property') or values.get('name') or '').lower()
            if key and values.get('content'):
                self.values[key] = values['content']


def _xhs_fetch(url, client):
    current = _safe_xhs_url(url)
    try:
        for _ in range(4):
            with client.stream('GET', current, headers={
                'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1',
                'Accept': 'text/html,application/xhtml+xml',
            }) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get('location')
                    if not location:
                        raise SupplierError('笔记链接已失效，请改贴正文', 422)
                    target = urljoin(current, location)
                    try:
                        current = _safe_xhs_url(target)
                    except SupplierError:
                        raise SupplierError('笔记跳转到登录或不可访问页面，请改贴正文', 422) from None
                    continue
                if response.status_code in (401, 403, 404, 410):
                    raise SupplierError('笔记可能已失效或需要登录，请改贴正文', 422)
                if response.status_code != 200:
                    raise SupplierError('暂时无法读取笔记，请稍后重试或改贴正文', 502)
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > 2 * 1024 * 1024:
                        raise SupplierError('笔记内容过大，请改贴正文', 422)
                    chunks.append(chunk)
                page = b''.join(chunks).decode('utf-8', errors='replace')
                break
        else:
            raise SupplierError('笔记链接跳转过多，请改贴正文', 422)
    except httpx.HTTPError:
        raise SupplierError('无法连接小红书，请检查链接或改贴正文', 502) from None
    meta = _Meta()
    meta.feed(page)
    title = meta.values.get('og:title', '') or meta.values.get('twitter:title', '')
    description = meta.values.get('og:description', '') or meta.values.get('description', '')
    # Some public note pages embed the full text in the initial state while the
    # social metadata is truncated. Decode a JSON string, never execute scripts.
    for match in re.finditer(r'"desc"\s*:\s*("(?:\\.|[^"\\])*")', page):
        try:
            candidate = json.loads(match.group(1))
        except ValueError:
            continue
        if len(candidate) > len(description) and len(candidate) <= 12000:
            description = candidate
    title, description = html.unescape(title).strip(), html.unescape(description).strip()
    if not description or any(s in description for s in ('登录后查看', '登录后继续', '笔记不存在', '内容无法展示')):
        raise SupplierError('笔记正文不可公开读取，可能需要登录或链接已失效，请改贴正文', 422)
    return title[:100], description[:12000], current


def _number(value):
    if value.isdigit():
        return int(value)
    if value in CN_NUM:
        return CN_NUM[value]
    if len(value) == 2 and value[0] == '十' and value[1] in CN_NUM:
        return 10 + CN_NUM[value[1]]
    return 0


def _item(name, note='', time=''):
    return {'name': name[:100], 'note': note[:2000], 'time': time}


def _take_time(part):
    links = tuple(URL.finditer(part))
    for match in TIME.finditer(part):
        if any(link.start() <= match.start() < link.end() for link in links):
            continue
        before, after = part[:match.start()], part[match.end():]
        # A leading time may touch a Chinese name. Elsewhere, keep the
        # word boundary so names and numbered identifiers stay intact.
        touches_word = after and (after[0].isalnum() or after[0] == '_')
        if touches_word and (before or after[0].isascii()):
            continue
        if TIME_UNIT.match(after) or TIME_LABEL.search(before):
            continue
        hour, minute = match.groups()
        return before + after, f'{hour.zfill(2)}:{minute}'
    return part, ''


def _extract_segment(segment):
    """Recognize explicitly formatted route/list entries; do not invent POIs."""
    items = []
    for raw in re.split(r'[\n\r]+', segment):
        line = raw.strip().strip('：:，,。；; ')
        line = re.sub(r'^\s*(?:[-*•·📍✅➡️🔹]|\d+[.、)）])+\s*', '', line).strip()
        if not line or line.startswith('#'):
            continue
        parts = re.split(r'\s*(?:→|➡|➜|—|->|\s+-\s+|[、，,])\s*', line)
        for part in parts:
            part = part.strip(' ：:。；;📍✨⭐️ ')
            part, when = _take_time(part)
            part = re.sub(r'^\s*(?:游览|前往|打卡|参观|到达|逛|去)\s*', '', part).strip(' ：:')
            # A sentence or promotional prose is not a reliable place name.
            if (2 <= len(part) <= 24 and not re.search(r'[！？!?。\n]', part)
                    and not re.search(r'(?:攻略|推荐|旅行|路线|出发|适合|可以|如果|记得|注意|安排|我们|住宿|时间|门票|公里|小时|分钟|上午|下午|晚上|分享|查看|复制|打开|没有地点|无法识别|今天|天气)', part)):
                items.append(_item(part, time=when))
    return items[:100]


def extract_text(text):
    """Preserve explicit day sections in source order; other places stay unplanned."""
    markers = list(DAY.finditer(text))
    days = []
    unscheduled = _extract_segment(text[:markers[0].start()] if markers else text)
    for index, marker in enumerate(markers):
        number = _number(next(value for value in marker.groups() if value))
        if not 1 <= number <= 30:
            continue
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        items = _extract_segment(text[marker.end():end])
        if items:
            days.append({'day_number': number, 'items': items})
    return days, unscheduled


def preview(value):
    value = value.strip()
    found = URL.search(value)
    if found:
        url = found.group(0).rstrip('.,;!?)]')
        host = (urlsplit(url).hostname or '').lower()
        if host == wikivoyage.HOST:
            title = wikivoyage.title_from_url(url)
            try:
                guide = wikivoyage.fetch_guide(title)
            except SupplierError as exc:
                raise SupplierError(f'{exc}，请稍后重试或改贴正文', exc.status_code) from None
            if not guide.names:
                raise SupplierError('未在维基导游页面识别到地点，请改贴正文', 422)
            return {'title': guide.title, 'source_url': guide.source_url, 'source_type': 'wikivoyage',
                    'license_url': wikivoyage.LICENSE_URL, 'days': [],
                    'unscheduled': [_item(name) for name in guide.names]}
        # Old app shares use HTTP for the short domain. Upgrade before the
        # first request so the token and redirects never travel in plaintext.
        if host in SHORT_HOSTS and url.startswith('http://'):
            url = 'https://' + url[len('http://'):]
        _safe_xhs_url(url)
        with httpx.Client(timeout=httpx.Timeout(10, connect=5), follow_redirects=False, trust_env=False) as client:
            title, body, source_url = _xhs_fetch(url, client)
        source_type = 'xiaohongshu'
    else:
        title, body, source_url, source_type = '导入的行程', value, '', 'text'
    days, unscheduled = extract_text(body)
    if not days and not unscheduled:
        raise SupplierError('未识别出明确的地点，请改贴包含地点名称的正文', 422)
    return {'title': title or '导入的行程', 'source_url': source_url, 'source_type': source_type,
            'days': days, 'unscheduled': unscheduled}
