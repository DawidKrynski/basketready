"""Forecast consumption at product/location/bucket grain, without double counting."""
from datetime import timedelta
from .logic import day


def expand(data, start, end):
    start, end = day(start), day(end)
    orders = [dict(r, source=r.get('source', 'orders')) for r in data['orders']
              if r.get('due') and r['qty'] > 0 and day(r['due']) <= end]
    if data.get('forecastExpanded'):
        return orders
    for bucket in data.get('forecast', []):
        first = day(bucket['start'])
        length = int(bucket['days'])
        if length <= 0:
            continue
        last = first + timedelta(days=length - 1)
        consumed = sum(r['qty'] for r in data['orders'] if r['basket'] == bucket['basket']
                       and r.get('location', 'LOC-WARE-001') == bucket['location']
                       and r.get('due') and first <= day(r['due']) <= last)
        daily = max(0, bucket['qty'] - consumed) / length
        for offset in range(length):
            stamp = first + timedelta(days=offset)
            if not start <= stamp <= end or daily <= 0:
                continue
            uid = f"FC-{bucket['uid']}-{stamp}"
            orders.append(dict(uid=uid, orderId=uid, basket=bucket['basket'], qty=daily,
                               unitValue=data.get('basketValues', {}).get(bucket['basket'], 0),
                               orderValue=0, due=stamp.isoformat(), source='forecast',
                               location=bucket['location'], customer='Demand plan'))
    return orders


def split(data, start, end):
    rows = expand(data, start, end)
    real = sum(r['qty'] for r in rows if r.get('source') != 'forecast')
    forecast = sum(r['qty'] for r in rows if r.get('source') == 'forecast')
    gross = consumed = 0
    for b in data.get('forecast', []):
        first, days = day(b['start']), int(b['days'])
        if days <= 0:
            continue
        overlap = max(0, (min(day(end), first + timedelta(days=days-1)) - max(day(start), first)).days + 1)
        gross += b['qty'] * overlap / days
        used = sum(r['qty'] for r in data['orders'] if r['basket'] == b['basket']
                   and r.get('location', 'LOC-WARE-001') == b['location'] and r.get('due')
                   and first <= day(r['due']) < first + timedelta(days=days))
        consumed += min(b['qty'], used) * overlap / days
    return dict(openOrders=round(real, 6), forecastGross=round(gross, 6),
                forecastConsumed=round(consumed, 6), forecastNet=round(forecast, 6),
                total=round(real + forecast, 6), horizonEnd=str(end))
