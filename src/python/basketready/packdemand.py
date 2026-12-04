"""Forecast consumption at product/location/bucket grain, without double counting."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import timedelta
import math
from .logic import day


def consumption_index(data):
    grouped = defaultdict(list)
    for row in data['orders']:
        if row.get('due') and row['qty'] > 0 and row.get('source') != 'forecast':
            grouped[(row['basket'], row.get('location', 'LOC-WARE-001'))].append(
                (day(row['due']), row['uid'], row['qty']))
    result = {}
    for key, rows in grouped.items():
        dates, quantities = [], [0]
        for stamp, _, qty in sorted(rows):
            dates.append(stamp)
            quantities.append(quantities[-1] + qty)
            if not math.isfinite(quantities[-1]):
                raise ValueError('Combined order quantity exceeds the supported numeric range')
        result[key] = dates, quantities
    return result


def buckets(data, start, end):
    """Expand only visible bucket dates; index order consumption once per call."""
    index = consumption_index(data)
    for bucket in sorted(data.get('forecast', []), key=lambda r: r['uid']):
        first = day(bucket['start'])
        days = bucket['days']
        if (isinstance(days, bool) or not isinstance(days, (int, float))
                or not math.isfinite(days) or days != int(days)):
            raise ValueError('Forecast bucket days must be a finite integer')
        length = int(days)
        if length <= 0:
            continue
        try:
            last = first + timedelta(days=length - 1)
        except OverflowError as exc:
            raise ValueError('Forecast bucket exceeds the supported date range') from exc
        visible_start, visible_end = max(start, first), min(end, last)
        if visible_start > visible_end:
            continue
        dates, quantities = index.get((bucket['basket'], bucket['location']), ([], [0]))
        consumed = quantities[bisect_right(dates, last)] - quantities[bisect_left(dates, first)]
        yield bucket, length, consumed, visible_start, visible_end


def expand(data, start, end):
    start, end = day(start), day(end)
    orders = [dict(r, source=r.get('source', 'orders')) for r in data['orders']
              if r.get('due') and r['qty'] > 0 and day(r['due']) <= end]
    if data.get('forecastExpanded'):
        return orders
    for bucket, length, consumed, visible_start, visible_end in buckets(data, start, end):
        daily = max(0, bucket['qty'] - consumed) / length
        if daily <= 0:
            continue
        for offset in range((visible_end - visible_start).days + 1):
            stamp = visible_start + timedelta(days=offset)
            uid = f"FC-{bucket['uid']}-{stamp}"
            orders.append(dict(uid=uid, orderId=uid, basket=bucket['basket'], qty=daily,
                               unitValue=data.get('basketValues', {}).get(bucket['basket'], 0),
                               orderValue=0, due=stamp.isoformat(), source='forecast',
                               location=bucket['location'], customer='Demand plan'))
    return orders


def split(data, start, end):
    start, end = day(start), day(end)
    rows = expand(data, start, end)
    real = sum(r['qty'] for r in rows if r.get('source') != 'forecast')
    forecast = sum(r['qty'] for r in rows if r.get('source') == 'forecast')
    gross = consumed = 0
    for b, days, used, visible_start, visible_end in buckets(data, start, end):
        overlap = (visible_end - visible_start).days + 1
        gross += b['qty'] * overlap / days
        consumed += min(b['qty'], used) * overlap / days
    return dict(openOrders=round(real, 6), forecastGross=round(gross, 6),
                forecastConsumed=round(consumed, 6), forecastNet=round(forecast, 6),
                total=round(real + forecast, 6), horizonEnd=str(end))
