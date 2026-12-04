"""Compare authenticated trip-list requests on one synthetic SQLite database."""
import argparse
import asyncio
import json
import math
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from secrets import token_hex
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ACCOUNTS = 4
TRIPS_PER_ACCOUNT = 100
DAYS = 6
ITEMS_PER_DAY = 5
SAVED_PLACES = 2
CONCURRENCY = 4


def seed(session):
    from app.db.models import User
    from app.db.trip_models import Trip, TripDay, TripItem, TripPlace

    epoch = datetime(2026, 1, 1)
    with session.begin() as db:
        db.add_all(User(id=i, username=f'benchmark_{i}', password_hash='unused') for i in range(1, ACCOUNTS + 1))
        for owner in range(1, ACCOUNTS + 1):
            db.add_all(Trip(
                user_id=owner, title=f'测试行程 {number}', destination='杭州',
                updated_at=epoch + timedelta(minutes=number),
                days=[TripDay(day_number=day, items=[
                    TripItem(sort_order=order, name=f'测试地点 {order}', note='地点备注' * 40,
                             activity='安排活动' * 30)
                    for order in range(ITEMS_PER_DAY)
                ]) for day in range(1, DAYS + 1)],
                places=[TripPlace(name=f'待安排地点 {place}') for place in range(SAVED_PLACES)],
            ) for number in range(TRIPS_PER_ACCOUNT))


@contextmanager
def capture_sql(engine):
    statements = []

    def record(_conn, _cursor, statement, parameters, _context, _many):
        statements.append((statement, parameters))

    event.listen(engine, 'before_cursor_execute', record)
    try:
        yield statements
    finally:
        event.remove(engine, 'before_cursor_execute', record)


async def inspect_request(client, engine, path, *, params=None):
    with capture_sql(engine) as statements:
        response = await client.get(path, params=params)
    response.raise_for_status()
    statement, parameters = next((sql, args) for sql, args in statements if '\nFROM trips' in sql)
    with engine.connect() as conn:
        explain = [row[3] for row in conn.exec_driver_sql(f'EXPLAIN QUERY PLAN {statement}', parameters)]
    return response, {'queries': len(statements), 'query_plan': explain}


async def measure(client, engine, path, requests):
    reference, evidence = await inspect_request(client, engine, path)
    for _ in range(5):
        (await client.get(path)).raise_for_status()

    async def run():
        started = perf_counter()
        response = await client.get(path)
        return (perf_counter() - started) * 1000, response.status_code

    samples = []
    for start in range(0, requests, CONCURRENCY):
        samples.extend(await asyncio.gather(*(run() for _ in range(min(CONCURRENCY, requests - start)))))
    times = sorted(elapsed for elapsed, code in samples if code == 200)
    cursor = reference.json().get('next_cursor')
    if cursor:
        _, evidence['next_page'] = await inspect_request(client, engine, path, params={'cursor': cursor})
    return {
        'items_per_response': len(reference.json()['items']),
        'response_bytes': len(reference.content),
        'errors': len(samples) - len(times),
        'p50_ms': round(median(times), 2) if times else None,
        'p95_ms': round(times[math.ceil(0.95 * len(times)) - 1], 2) if times else None,
        **evidence,
    }


async def compare(requests):
    from app.db.database import SessionLocal, engine, init_db
    from app.main import app
    from app.security import create_token

    try:
        seed(SessionLocal)
        headers = {'Authorization': f'Bearer {create_token(1)}'}
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                               base_url='http://benchmark', headers=headers) as client:
            with engine.begin() as conn:
                conn.execute(text('DROP INDEX ix_trips_user_updated_id'))
            engine.dispose()
            legacy = await measure(client, engine, '/api/trips', requests)
            init_db()
            engine.dispose()
            summaries = await measure(client, engine, '/api/trips/summaries', requests)
        return {'sqlite': sqlite3.sqlite_version, 'accounts': ACCOUNTS, 'trips_per_account': TRIPS_PER_ACCOUNT,
                'days_per_trip': DAYS, 'items_per_day': ITEMS_PER_DAY, 'saved_places_per_trip': SAVED_PLACES,
                'requests_per_endpoint': requests, 'concurrency': CONCURRENCY, 'legacy': legacy, 'summaries': summaries}
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--requests', type=int, default=80)
    args = parser.parse_args()
    if args.requests < 1:
        parser.error('--requests must be positive')
    with TemporaryDirectory(prefix='travel-trip-list-benchmark-') as directory:
        os.environ['TRAVEL_DATA_DIR'] = directory
        env_file = Path(directory) / 'benchmark.env'
        env_file.touch()
        os.environ['TRAVEL_ENV_FILE'] = str(env_file)
        os.environ['JWT_SECRET'] = token_hex(32)
        os.environ['TRAVEL_SHARED_LIMITS'] = 'false'
        print(json.dumps(asyncio.run(compare(args.requests)), indent=2))


if __name__ == '__main__':
    main()
