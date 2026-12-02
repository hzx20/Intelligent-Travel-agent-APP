"""Public destination suggestions and curated itinerary catalog."""
from threading import Lock
from time import monotonic

from cachetools import TTLCache
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.shared_limits import _shared_peer
from app.db.database import get_db
from app.db.models import Spot
from app.services.featured_trips import get_trip, list_trips, place_profile
from app.services.featured_weather import short_forecast

router = APIRouter(tags=['travel catalog'])
_weather_peers = TTLCache(maxsize=2048, ttl=60)
_weather_lock = Lock()

# Province and prefecture-level cities; existing district candidates are added
# from the local spot database. Names are kept separate from display regions.
REGIONS = {
    '北京市': '北京', '天津市': '天津', '上海市': '上海', '重庆市': '重庆',
    '河北省': '石家庄 唐山 秦皇岛 邯郸 邢台 保定 张家口 承德 沧州 廊坊 衡水',
    '山西省': '太原 大同 阳泉 长治 晋城 朔州 晋中 运城 忻州 临汾 吕梁',
    '内蒙古自治区': '呼和浩特 包头 乌海 赤峰 通辽 鄂尔多斯 呼伦贝尔 巴彦淖尔 乌兰察布 兴安盟 锡林郭勒盟 阿拉善盟',
    '辽宁省': '沈阳 大连 鞍山 抚顺 本溪 丹东 锦州 营口 阜新 辽阳 盘锦 铁岭 朝阳 葫芦岛',
    '吉林省': '长春 吉林 四平 辽源 通化 白山 松原 白城 延边',
    '黑龙江省': '哈尔滨 齐齐哈尔 鸡西 鹤岗 双鸭山 大庆 伊春 佳木斯 七台河 牡丹江 黑河 绥化 大兴安岭',
    '江苏省': '南京 无锡 徐州 常州 苏州 南通 连云港 淮安 盐城 扬州 镇江 泰州 宿迁',
    '浙江省': '杭州 宁波 温州 嘉兴 湖州 绍兴 金华 衢州 舟山 台州 丽水',
    '安徽省': '合肥 芜湖 蚌埠 淮南 马鞍山 淮北 铜陵 安庆 黄山 滁州 阜阳 宿州 六安 亳州 池州 宣城',
    '福建省': '福州 厦门 莆田 三明 泉州 漳州 南平 龙岩 宁德',
    '江西省': '南昌 景德镇 萍乡 九江 新余 鹰潭 赣州 吉安 宜春 抚州 上饶',
    '山东省': '济南 青岛 淄博 枣庄 东营 烟台 潍坊 济宁 泰安 威海 日照 临沂 德州 聊城 滨州 菏泽',
    '河南省': '郑州 开封 洛阳 平顶山 安阳 鹤壁 新乡 焦作 濮阳 许昌 漯河 三门峡 南阳 商丘 信阳 周口 驻马店 济源',
    '湖北省': '武汉 黄石 十堰 宜昌 襄阳 鄂州 荆门 孝感 荆州 黄冈 咸宁 随州 恩施 仙桃 潜江 天门 神农架',
    '湖南省': '长沙 株洲 湘潭 衡阳 邵阳 岳阳 常德 张家界 益阳 郴州 永州 怀化 娄底 湘西',
    '广东省': '广州 韶关 深圳 珠海 汕头 佛山 江门 湛江 茂名 肇庆 惠州 梅州 汕尾 河源 阳江 清远 东莞 中山 潮州 揭阳 云浮',
    '广西壮族自治区': '南宁 柳州 桂林 梧州 北海 防城港 钦州 贵港 玉林 百色 贺州 河池 来宾 崇左',
    '海南省': '海口 三亚 三沙 儋州 五指山 琼海 文昌 万宁 东方',
    '四川省': '成都 自贡 攀枝花 泸州 德阳 绵阳 广元 遂宁 内江 乐山 南充 眉山 宜宾 广安 达州 雅安 巴中 资阳 阿坝 甘孜 凉山',
    '贵州省': '贵阳 六盘水 遵义 安顺 毕节 铜仁 黔西南 黔东南 黔南',
    '云南省': '昆明 曲靖 玉溪 保山 昭通 丽江 普洱 临沧 楚雄 红河 文山 西双版纳 大理 德宏 怒江 迪庆',
    '西藏自治区': '拉萨 日喀则 昌都 林芝 山南 那曲 阿里',
    '陕西省': '西安 铜川 宝鸡 咸阳 渭南 延安 汉中 榆林 安康 商洛',
    '甘肃省': '兰州 嘉峪关 金昌 白银 天水 武威 张掖 平凉 酒泉 庆阳 定西 陇南 临夏 甘南',
    '青海省': '西宁 海东 海北 黄南 海南 海南藏族自治州 果洛 玉树 海西',
    '宁夏回族自治区': '银川 石嘴山 吴忠 固原 中卫',
    '新疆维吾尔自治区': '乌鲁木齐 克拉玛依 吐鲁番 哈密 昌吉 博尔塔拉 巴音郭楞 阿克苏 克孜勒苏 喀什 和田 伊犁 塔城 阿勒泰 石河子 阿拉尔 图木舒克 五家渠 北屯 铁门关 双河 可克达拉 昆玉 胡杨河 新星 白杨',
    '香港特别行政区': '香港', '澳门特别行政区': '澳门', '台湾省': '台北 新北 桃园 台中 台南 高雄 基隆 新竹 嘉义',
}

NON_CITIES = {'兴安盟', '锡林郭勒盟', '阿拉善盟', '延边', '大兴安岭', '恩施', '神农架', '湘西',
              '阿坝', '甘孜', '凉山', '黔西南', '黔东南', '黔南', '楚雄', '红河', '文山',
              '西双版纳', '大理', '德宏', '怒江', '迪庆', '阿里', '临夏', '甘南', '海北', '黄南',
              '海南', '海南藏族自治州', '果洛', '玉树', '海西', '昌吉', '博尔塔拉', '巴音郭楞',
              '阿克苏', '克孜勒苏', '喀什', '和田', '伊犁', '塔城', '阿勒泰'}


@router.get('/api/destinations/suggest')
def suggest_destinations(q: str = Query('', max_length=100), db: Session = Depends(get_db)):
    query = q.strip().casefold()
    if not query:
        return {'items': []}
    candidates = []
    seen = set()

    def add(name, region):
        key = (name, region)
        if key not in seen and query in name.casefold():
            seen.add(key)
            candidates.append({'name': name, 'region': region})

    for province, cities in REGIONS.items():
        add(province, '中国' + province)
        for city in cities.split():
            if city in ('北京', '天津', '上海', '重庆', '香港', '澳门'):
                continue
            name = city if city in NON_CITIES or city.endswith(('市', '盟', '地区')) else city + '市'
            add(name, '中国' + province + name)

    rows = (db.query(Spot.city, Spot.district)
            .filter(Spot.city.isnot(None), Spot.city != '', Spot.district.isnot(None), Spot.district != '')
            .distinct().all())
    for city, district in rows:
        add(district, '中国' + city + district)
    candidates.sort(key=lambda v: (not v['name'].casefold().startswith(query), len(v['name']), v['name'], v['region']))
    return {'items': candidates[:30]}


@router.get('/api/featured-trips')
def featured_trips(destination: str = Query('', max_length=100)):
    return {'items': list_trips(destination)}


@router.get('/api/featured-trips/{trip_id}')
def featured_trip(trip_id: str):
    trip = get_trip(trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail='精选行程不存在')
    return trip


@router.get('/api/featured-trips/{trip_id}/weather')
def featured_weather(trip_id: str, response: Response, city: str | None = Query(None, max_length=30)):
    trip = get_trip(trip_id)
    if trip is None:
        raise HTTPException(404, '精选行程不存在')
    cities = trip['weather_cities']
    if city is not None and city not in cities:
        raise HTTPException(422, '请选择这条路线的城市')
    result = short_forecast(city or cities[0])
    response.headers['Cache-Control'] = 'no-store'
    return result


@router.get('/api/destinations/weather')
def destination_weather(request: Request, response: Response, city: str = Query(min_length=1, max_length=100)):
    city = city.strip()
    if not city:
        raise HTTPException(422, '请填写目的地')
    peer = request.client.host if request.client else 'unknown'
    now = monotonic()
    if not _shared_peer(peer):
        with _weather_lock:
            recent = [stamp for stamp in _weather_peers.get(peer, ()) if now - stamp < 60]
            if len(recent) >= 30:
                raise HTTPException(429, '天气查询较频繁，请稍后重试')
            recent.append(now)
            _weather_peers[peer] = recent
    response.headers['Cache-Control'] = 'no-store'
    return short_forecast(city)


@router.get('/api/featured-places/profile')
def featured_place_profile(destination: str = Query(min_length=1, max_length=100),
                           name: str = Query(min_length=1, max_length=160)):
    return {'profile': place_profile(destination, name)}
