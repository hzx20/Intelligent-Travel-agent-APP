"""Three-day outlook for the catalog's predefined stops, in their local time."""
from datetime import datetime, timedelta, timezone
from threading import Condition

from cachetools import TLRUCache, cached

from app.core.config import settings
from app.services import weather


def _expires(_key, result, now):
    return now + (900 if result['ok'] else 30)


@cached(cache=TLRUCache(maxsize=64, ttu=_expires), condition=Condition())
def _load_city(city):
    if not settings.qweather_api_key and not settings.amap_api_key:
        return {'ok': False}
    return weather.fetch_weather(city_name=city)


def short_forecast(city):
    report = _load_city(city)
    today = datetime.now(timezone(timedelta(hours=8))).date()
    dates = [(today + timedelta(days=offset)).isoformat() for offset in range(3)]
    by_date = {day['date']: day for day in report.get('casts', []) if day.get('date') in dates}
    casts = [by_date[date] for date in dates if date in by_date]
    if not report.get('ok') or not casts:
        return {'ok': False, 'city': city, 'casts': []}
    return {'ok': True, 'city': city, 'place_name': report.get('city') or city,
            'casts': casts, 'today': dates[0],
            'provider': report.get('provider', 'amap'), 'source': report.get('source', '高德地图'),
            'attributions': report.get('attributions', [])}
