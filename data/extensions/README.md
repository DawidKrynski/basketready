# Synthetic warehouse weather

`weather-replay.json` is a deterministic, synthetic UTC hourly series for
Harrisburg, Pennsylvania, December 7-24, 2026. It is not measured or forecast
weather. Ordinary hours are 45-65% RH; December 14-15 have a damp episode
at 85-92% RH. Temperature is illustrative.

Replay is the default demo mode and deliberately loads the full scenario,
including future days relative to the December 11 business snapshot.
Live mode uses warehouse coordinates from SCO and Open-Meteo hourly weather.
If live retrieval fails, the service marks the live data stale and keeps the
last live observations. It never substitutes this replay for live weather.

The default 70% RH limit is a configurable operational assumption: hard candy
and candy canes can absorb moisture and become sticky in humid storage.
It is not a food safety or manufacturer storage specification.

## Synthetic packing extensions

These CSVs are invented operational assumptions, not additional CrunchCo facts.
Setup inserts missing rows on top of CrunchCo and preserves later edits.

- `bom-alternates.csv`: native BOM `isAlternate` and `substituteFor` fields.
  Shortbread tins may replace butter-cookie packs in cookie assortments, at
  the same pack count. The named gingerbread and house kit remain mandatory.
  Approval implies customer acceptance of package size and allergen labels.
- `lot-zones.csv`: deterministic dock, ambient and dry room assignments for
  every source lot. SCO custom object PackLotZone links by inventory uid.
- `component-sensitivity.csv`: PackComponent classifies cookies, candy,
  chocolate, popcorn and chocolate pretzels as moisture-sensitive. This is
  an inspection policy, not a manufacturer or food safety specification.
- `assumptions.csv`: configurable money and receipt assumptions with a rationale
  in each row; values are stored in SC_Data.PackAssumption. Change the native
  rows to configure the engine. Setup does not overwrite them.

PackLotZone, PackComponent, PackAssumption and PackExpedite are created through
`/api/SC/scmodel/v1/objects`. Custom objects keep operational metadata separate
from shipped classes and use the verified native model API. PackExpedite stores
an explicit PO-linked expedite flag and confirmed planning arrival date.

## Waste and buying assumptions

`promotionRecovery=0.50` and `donationDeduction=0.10` are fractions of weighted
purchase cost, not product selling price. `disposalPerUnit=0.02` estimates avoided
disposal for donated units. Existing `handlingPerUnit=0.02` also applies to
promotion/donation. Expired and humidity-held units cannot recover promotion or
donation value. These assumptions require local commercial/eligibility checks.

`PackDisposition` is an append-only native SCO custom record linking lot, quantity,
disposition and decision UID. Packing and lot APIs subtract these records; raw
source inventory quantity is retained for audit. PO decisions amend native fields
and persist the planning policy/decision receipt. See [the model](../../docs/engine.md).
