"""Rebuild the explicitly synthetic review scenario from CrunchCo product names."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
products = {r['ID']: r['Name'] for r in csv.DictReader((ROOT / 'data/crunchco/products.csv').open())}
boms = list(csv.DictReader((ROOT / 'data/crunchco/BOM.csv').open()))

def save(name, data):
    (HERE / (name + '.json')).write_text(json.dumps(data, indent=2) + '\n')

due = [640, 760, 800, 520, 440, 660, 680, 700]
now = [410, 540, 570, 310, 440, 500, 440, 600]
horizon = [590, 680, 710, 460, 440, 600, 540, 600]
risk = [2150, 3840, 5670, 2820, 0, 2700, 4340.5, 9730]
parts = ['PART004', 'PART001', 'PART015', 'PART004', None, 'PART015', 'PART001', 'PART004']
details = {
    'PART004': ('late-inbound', 'Golden Oven Bakery has 320 units inbound. Risk-adjusted arrival is Dec 16; packing needs them sooner.'),
    'PART001': ('humidity-hold', 'Candy canes in Zone B are on humidity hold. Inspect and release stock before packing.'),
    'PART015': ('shelf-life', '300 chocolate pretzel bags expire within 21 days and cannot be used. Fresh stock is due Dec 18.'),
}
baskets = []
for i in range(8):
    pid = f'PROD{i+1:03}'
    part = parts[i]
    components = []
    for row in boms:
        if row['ProductId'] == pid and row['Is Alternate'] == 'NO':
            qty = float(row['Quantity'])
            components.append(dict(componentId=row['ItemId'], qtyPerBasket=qty, eligibleNow=now[i]*qty,
                                   inboundInHorizon=(horizon[i]-now[i])*qty,
                                   excluded=[dict(reason='expires within 21 days', qty=300 if row['ItemId']=='PART015' else 0)]))
    baskets.append(dict(productId=pid, name=products[pid], basketsDue=due[i], packableNow=now[i],
                        packableInHorizon=horizon[i], shortfall=due[i]-horizon[i], valueAtRisk=risk[i],
                        bottleneck=None if not part else dict(componentId=part, name=products[part], reason=details[part][0], detail=details[part][1]), components=components))
blockers=[]
for part,ids,value,orders,options in [
    ('PART004',[0,3,7],14700,52,[('Expedite Golden Oven delivery','Bring 320 fresh packs forward to today; reserve stock for the earliest orders.',640,14700,320),('Split the Golden Oven delivery','Bring a partial shipment forward and reserve it for the earliest store orders.',210,6100,130),('Prioritize earliest store deliveries','Reserve available stock for overdue and higher-value orders.',0,3900,0)]),
    ('PART015',[2,5],8370,31,[('Bring forward fresh pretzel stock','Expedite a fresh lot with enough shelf life for store delivery.',480,8370,240),('Re-sequence chocolate orders','Allocate existing eligible stock to the earliest store deliveries.',0,4200,0)]),
    ('PART001',[1,6],8180.5,28,[('Inspect and move to the dry zone','Release only units that pass inspection and reserve them for packing.',110,8180.5,180),('Keep the hold and wait for fresh stock','Keep affected units out of the pick list; use the next eligible receipt.',0,2200,100)]),
]:
    uid=f'BR-BLK-{part}-20261211'
    opts=[dict(option=chr(65+j),name=name,description=description,costImpact=cost,savedValue=saved,savedBaskets=count,recommended=j==0) for j,(name,description,cost,saved,count) in enumerate(options)]
    blocker=dict(issueUid=uid,status='workflow',type='component-shortage',title=products[part]+' need attention',componentId=part,affectedBaskets=[f'PROD{i+1:03}' for i in ids],affectedOrders=orders,valueAtRisk=value,options=opts)
    blockers.append(blocker)
    orderlist=[dict(orderId=f'SO-REVIEW-{part}-{j+1}',customer=['Northside Market','Pine Street Stores','Lakeside Grocery'][j%3],basket=products[f'PROD{i+1:03}'],qty=30+j*10,requestedShipDate='2026-12-11',value=1200+j*400) for j,i in enumerate(ids)]
    save(uid,dict(blocker,rootCause=details[part][1],impact=f'{orders} store orders depend on this component. ${value:,.2f} is at risk across {len(ids)} basket types.',affectedOrderList=orderlist))
    nodes=[dict(id='shipment',type='shipment',label='Inbound supplier delivery',value=320),dict(id=part,type='component',label=products[part],value=320)]
    edges=[dict(from_='shipment',to=part,label='Inbound stock')]
    for j,i in enumerate(ids):
        pid=f'PROD{i+1:03}'
        nodes.append(dict(id=pid,type='basket',label=products[pid],value=due[i]-now[i]))
        nodes.append(dict(id=f'orders-{j}',type='order',label=f'{orders//len(ids)+(j==0)*(orders%len(ids))} store orders',value=orders//len(ids)+(j==0)*(orders%len(ids))))
        edges.extend([dict(from_=part,to=pid,label='Required'),dict(from_=pid,to=f'orders-{j}',label='Cannot fill'),dict(from_=f'orders-{j}',to='value',label='At risk')])
    nodes.append(dict(id='value',type='value',label=f'${value:,.2f} at risk',value=value))
    save('graph-'+part,dict(nodes=nodes,edges=[{'from':e['from_'],'to':e['to'],'label':e['label']} for e in edges],valueAtRisk=value))
plan=dict(asOf='2026-12-11',horizonDays=7,planVersion='fixture-v1',totals=dict(ordersDue=412,ordersPackable=301,basketsDue=sum(due),basketsPackableNow=sum(now),basketsPackableInHorizon=sum(horizon),valueDue=182340,valueAtRisk=sum(risk)),baskets=baskets,blockers=blockers)
assert sum(now) == 3810 and sum(due) == 5200 and sum(horizon) == 4620
for basket in baskets:
    if basket['bottleneck']:
        assert basket['bottleneck']['componentId'] in [c['componentId'] for c in basket['components']]
for blocker in blockers:
    for pid in blocker['affectedBaskets']:
        assert blocker['componentId'] in [c['componentId'] for b in baskets if b['productId'] == pid for c in b['components']]
save('pack-plan',plan)
lines=[]
for basket in baskets:
    for j,c in enumerate(basket['components']):
        part=c['componentId']
        lines.append(dict(lotUid=f'REVIEW-{part}',lotNumber=f'LOT-{part}-FRESH',componentId=part,componentName=products[part],qty=c['qtyPerBasket']*basket['packableNow'],zone='A / Dry goods' if int(part[-3:])<7 else 'C / Cool storage',basketProductId=basket['productId'],salesOrderId=f"SO-REVIEW-{basket['productId']}",salesOrderLineId=f"SOL-REVIEW-{basket['productId']}-{j}"))
save('pick-list',dict(planVersion='fixture-v1',lines=sorted(lines,key=lambda l:(l['zone'],l['componentId']))))
for policy in ('none','recommended'):
    values=([3810,320,280,210,180,120,90,80,50,40,20,0,0,0] if policy=='none' else [4130,380,310,290,240,180,160,130,110,90,70,40,20,0])
    days=[dict(date=f'2026-12-{11+i:02}',basketsPacked=n,ordersShippedOnTime=round(n/13),ordersLate=8 if policy=='none' else 3,valueShippedOnTime=round(n*35.065,2),valueLost=2232.18 if policy=='none' else 710.35) for i,n in enumerate(values)]
    save('simulate-'+policy,dict(policy=policy,days=days,totals={k:round(sum(d[k] for d in days),2) for k in days[0] if k!='date'}))
lots=[dict(uid='REVIEW-PART004-OLD',lotNumber='GB-1126',locationId='LOC-WARE-001',available=300,expirationDate='2026-12-28',daysLeft=17,eligible=False,reason='expires within 21 days'),dict(uid='REVIEW-PART004',lotNumber='GB-1208',locationId='LOC-WARE-001',available=1390,expirationDate='2027-02-14',daysLeft=65,eligible=True,reason=None)]
save('lots',dict(item='PART004',asOf='2026-12-11',minDays=21,lots=lots))
save('lots-next',dict(item='PART004',asOf='2026-12-11',minDays=21,lot={k:v for k,v in lots[1].items() if k not in ('eligible','reason')},skipped=[{k:lots[0][k] for k in ('uid','expirationDate','reason')}]))
save('summary',dict(asOf='2026-12-11',kpis={},humidityExposure={}))
save('decide',dict(issueUid=blockers[0]['issueUid'],option='A',status='closed',reservations=9,pickListLines=9,planVersion='fixture-v3',replayed=False))
save('stale-plan',dict(error='stale-plan',currentPlanVersion='fixture-v2'))

# Forward-compatible UI review data. Values and action effects are synthetic.
from copy import deepcopy
monday = deepcopy(plan)
monday.update(asOf='2026-12-14', planDate='2026-12-14', snapshotDate='2026-12-11')
monday['headline'] = dict(packReadyToday=3810, basketsDueThisWeek=5200, wasteValue=134890.75,
                         wasteUnits=61189, unneededPoValue=466125.20, valueAtRisk=31250.50)
monday['decisions'] = []
for kind, index, title, cause, options in [
    ('shortage', 0, 'Gingerbread Cookies need an earlier delivery',
     'An open order needs these cookies before the risk-adjusted delivery date.', None),
    ('waste', 1, 'Chocolate Pretzels will be left on the shelf',
     'Projected basket demand will not consume this lot before its remaining shelf life falls to 21 days.',
     [('Put it in this week\'s baskets first', 'Move eligible lots ahead in the packing sequence.', 0, 4200, 0),
      ('Offer to stores as a short-dated promotion', 'Record an agreed promotion for the remaining eligible units.', 240, 6100, 0),
      ('Donate to the food bank', 'Record the donation and remove those units from available stock.', 50, 900, 0),
      ('Write off', 'Record disposal of the unusable units.', 0, 0, 0)]),
    ('buying', 0, 'Golden Oven delivery is ahead of demand',
     'Eligible stock and earlier receipts already cover projected demand before these units become unusable.',
     [('Postpone delivery to Jan 4', 'Ask the supplier to move the delivery to the next demand window.', 0, 8100, 0),
      ('Reduce quantity to 120', 'Record a smaller purchase order after supplier confirmation.', 0, 6100, 0),
      ('Keep as is', 'Accept the current delivery and its projected unused stock.', 0, 0, 0)]),
    ('humidity', 2, 'Inspect moisture-sensitive stock in Zone B',
     'The weather alert indicates damp conditions. Inspect the warehouse before releasing held lots.', None),
]:
    detail = deepcopy(json.loads((HERE / (blockers[index]['issueUid'] + '.json')).read_text()))
    detail.update(issueUid='REVIEW-' + kind, type=kind, title=title, rootCause=cause)
    if options:
        detail['options'] = [dict(option=chr(65+i),name=name,description=description,costImpact=cost,
                                  savedValue=value,recommended=i==0)
                             for i,(name,description,cost,value,_) in enumerate(options)]
        detail['affectedOrderList'] = []
    monday['decisions'].append(detail)
    save(detail['issueUid'], detail)
save('pack-plan-v2', monday)
