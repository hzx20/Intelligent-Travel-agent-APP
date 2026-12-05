"""Curated, read-only itineraries. Counts always derive from the day data."""
from copy import deepcopy
from urllib.parse import quote

from app.services.featured_places import MAP_POINTS, PLACES, driving_point_for


def place(name, lng, lat, time='', note='', kind='景点'):
    profile = PLACES[name]
    point = MAP_POINTS.get(name)
    amap_id = point.amap_id if point else ''
    return {'name': name, 'kind': kind, 'start_time': time, 'note': note,
            'lng': point.lng if point else lng, 'lat': point.lat if point else lat,
            **profile._asdict(), 'activity': profile.highlight,
            'source': '精选行程', 'amap_id': amap_id, 'driving_point': driving_point_for(amap_id)}


def day(number, theme, *items):
    return {'day_number': number, 'theme': theme, 'items': list(items)}


def cover_photo(trip_id, title, author, filename, license_version):
    return {
        'cover_url': f'/featured-covers/{trip_id}.webp',
        'cover_credit': {
            'title': title,
            'author': author,
            'source_url': f'https://commons.wikimedia.org/wiki/File:{quote(filename)}',
            'license_name': f'CC BY-SA {license_version}',
            'license_url': f'https://creativecommons.org/licenses/by-sa/{license_version}/',
            'changes': '缩放并转换为 WebP，页面按卡片尺寸裁切',
        },
    }


# Unverified coordinates are approximate and used only on the overview map.
TRIPS = [
    {'id': 'qinghai-xining-3', 'title': '西宁与青海湖｜3日游', 'destination': '青海省',
     'aliases': ['青海', '西宁'], 'theme': '山水秘境', 'recommendation_category': '小众秘境', 'homepage_order': 4,
     'description': '从西宁出发，走过高原湖泊与藏传佛教文化地标。高原旅行请根据身体状况调整节奏。',
     **cover_photo('qinghai-xining-3', '青海湖二郎剑', 'Charlie fong',
                   'Qinghailakeerlangjian.png', '4.0'),
     'days': [
         day(1, '西宁初见', place('青海省博物馆',101.754,36.637,'09:30'), place('东关清真大寺',101.802,36.617,'14:00'), place('莫家街',101.783,36.619,'17:00',kind='美食')),
         day(2, '高原湖光', place('日月山',101.104,36.508,'09:00'), place('青海湖二郎剑景区',100.681,36.589,'11:30'), place('茶卡盐湖',99.080,36.791,'16:00')),
         day(3, '宗教与城市', place('塔尔寺',101.568,36.487,'09:00'), place('西宁人民公园',101.753,36.636,'15:00')),
     ]},
    {'id': 'qinghai-lakes-4', 'title': '青海湖与柴达木｜4日环游', 'destination': '青海省',
     'aliases': ['青海', '西宁', '海西'], 'theme': '山水秘境', 'recommendation_category': '小众秘境', 'homepage_order': 5,
     'description': '沿青海湖、盐湖与柴达木盆地前行，体验不同颜色的高原风景。',
     **cover_photo('qinghai-lakes-4', '茶卡盐湖铁路', '西安兵马俑',
                   '茶卡盐湖天空之境02.jpg', '4.0'),
     'days': [
         day(1, '青海湖', place('西宁',101.778,36.617,'08:00',kind='交通'), place('青海湖二郎剑景区',100.681,36.589,'11:30'), place('黑马河',99.778,36.722,'16:30')),
         day(2, '盐湖与荒漠', place('茶卡盐湖',99.080,36.791,'09:00'), place('德令哈',97.370,37.374,'16:30',kind='地点')),
         day(3, '柴达木色彩', place('翡翠湖',95.447,37.753,'09:00'), place('大柴旦镇',95.364,37.851,'17:00',kind='地点')),
         day(4, '返程', place('德令哈',97.370,37.374,'09:00',kind='交通'), place('西宁',101.778,36.617,'17:00',kind='交通')),
     ]},
    {'id': 'hangzhou-west-lake-2', 'title': '杭州湖山漫游｜2日游', 'destination': '杭州市',
     'aliases': ['杭州', '浙江'], 'theme': '城市漫游',
     'description': '以西湖与茶山为线索，慢慢走过杭州的湖光与人文。',
     **cover_photo('hangzhou-west-lake-2', '杭州西湖与雷峰塔', 'Daniel Vorndran / DXR',
                   'Leifeng_Pagoda_and_West_Lake,_Hangzhou_120529_2.jpg', '3.0'),
     'days': [
         day(1, '西湖', place('断桥残雪',120.148,30.259,'09:00'), place('白堤',120.140,30.256,'10:00'), place('苏堤',120.133,30.242,'14:00'), place('雷峰塔',120.148,30.231,'16:00')),
         day(2, '山寺茶香', place('灵隐寺',120.102,30.240,'09:00'), place('龙井村',120.111,30.205,'14:00'), place('河坊街',120.172,30.243,'18:00',kind='美食')),
     ]},
    {'id': 'chengdu-city-2', 'title': '成都慢生活｜2日游', 'destination': '成都市',
     'aliases': ['成都', '四川'], 'theme': '城市漫游',
     'description': '看熊猫、逛老街，在公园与茶馆里感受成都的悠闲。',
     **cover_photo('chengdu-city-2', '成都大熊猫繁育研究基地', 'Jimmyshjj',
                   'Chengdu_Research_Base_of_Giant_Panda_Breeding,_201907,_10.jpg', '4.0'),
     'days': [
         day(1, '熊猫与街巷', place('成都大熊猫繁育研究基地',104.148,30.732,'09:00'), place('文殊院',104.072,30.679,'14:00'), place('宽窄巷子',104.055,30.671,'16:30')),
         day(2, '公园与老成都', place('人民公园',104.057,30.662,'09:30'), place('武侯祠',104.048,30.646,'14:00'), place('锦里',104.052,30.646,'16:00')),
     ]},
    {'id': 'dujiangyan-2', 'title': '都江堰两日游｜古堰与青城山', 'destination': '都江堰市',
     'aliases': ['都江堰', '四川', '成都周边'], 'theme': '山水秘境',
     'recommendation_category': '到县城去', 'homepage_order': 1,
     'description': '走近岷江边的古代水利工程，漫步灌县古城，再到青城山寻访林间山景。',
     **cover_photo('dujiangyan-2', '都江堰全景', '星星',
                   'Dujiang_Weir.jpg', '4.0'),
     'days': [
         day(1, '拜水与古城', place('都江堰景区', None, None, '09:00'), place('灌县古城', None, None, '15:00'), place('南桥', None, None, '18:00')),
         day(2, '青城山林', place('青城山', None, None, '09:00')),
     ]},
    {'id': 'tonglu-2', 'title': '桐庐两日游｜富春江畔与山林', 'destination': '桐庐县',
     'aliases': ['桐庐', '浙江', '杭州周边'], 'theme': '山水秘境',
     'recommendation_category': '到县城去', 'homepage_order': 2,
     'description': '沿富春江看山水，走进溶洞和溪谷，感受桐庐的江城与山林。',
     **cover_photo('tonglu-2', '桐庐富春江', 'Gisling',
                   '桐庐富春江.JPG', '3.0'),
     'days': [
         day(1, '富春江畔', place('严子陵钓台', None, None, '09:00'), place('桐君山', None, None, '15:00')),
         day(2, '溶洞与溪谷', place('瑶琳仙境', None, None, '09:00'), place('大奇山国家森林公园', None, None, '14:00')),
     ]},
    {'id': 'anji-2', 'title': '安吉两日游｜竹乡与山景', 'destination': '安吉县',
     'aliases': ['安吉', '浙江', '湖州'], 'theme': '山水秘境',
     'recommendation_category': '到县城去', 'homepage_order': 3,
     'description': '从竹园和自然博物馆走到乡村与高山，慢慢体验安吉的山水。',
     **cover_photo('anji-2', '安吉竹林', 'Fanghong',
                   'Bamboo_Forest_In_Zhejiang.JPG', '3.0'),
     'days': [
         day(1, '竹乡与自然', place('安吉竹博园', None, None, '09:00'), place('浙江自然博物院安吉馆', None, None, '14:00')),
         day(2, '乡村与山景', place('余村', None, None, '09:00'), place('江南天池', None, None, '14:00')),
     ]},
]


def summary(trip):
    return {**{k: deepcopy(v) for k, v in trip.items() if k not in ('days', 'aliases')},
            'weather_cities': list(dict.fromkeys(item['weather_city'] for day in trip['days'] for item in day['items'])),
            'day_count': len(trip['days']),
            'place_count': sum(len(day['items']) for day in trip['days'])}


def list_trips(destination=''):
    query = destination.strip().casefold()
    return [summary(t) for t in TRIPS if not query or any(query in a.casefold() or a.casefold() in query
            for a in [t['destination'], *t['aliases']])]


def get_trip(trip_id):
    trip = next((t for t in TRIPS if t['id'] == trip_id), None)
    return {**summary(trip), 'days': deepcopy(trip['days'])} if trip else None


def place_profile(destination, name):
    """Limit name matches to this catalog destination or the stop's own city."""
    name = name.strip()
    destination = destination.strip().removesuffix('市').removesuffix('县').removesuffix('省')
    profile = PLACES.get(name)
    if not destination or not profile:
        return None
    in_catalog = any(trip['destination'].rstrip('省市') == destination and
                     any(item['name'] == name for day in trip['days'] for item in day['items'])
                     for trip in TRIPS)
    if not in_catalog and destination != profile.weather_city:
        return None
    point = MAP_POINTS.get(name)
    return {**profile._asdict(), 'driving_point': driving_point_for(point.amap_id) if point else None}
