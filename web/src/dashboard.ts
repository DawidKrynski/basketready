import { addDays, dateLabel, escape as e, money, number as n } from "./api";
import type { Basket, Blocker, BlockerDetail, Option, Plan } from "./types";

const kinds = {
  shortage: {
    name: "Shortage",
    label: "Not enough to pack",
    exposure: "unfilled demand",
    icon: "M3 8l9-5 9 5v9l-9 5-9-5zM3 8l9 5 9-5M12 13v9",
  },
  waste: {
    name: "Expiry",
    label: "Will expire before it ships",
    exposure: "stock at cost",
    icon: "M12 7v5l4 2M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0",
  },
  buying: {
    name: "Buying",
    label: "Order arrives when we cannot use it",
    exposure: "excess purchases",
    icon: "M2 4h3l3 12h11l3-9H6M10 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0M19 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0",
  },
  humidity: {
    name: "Humidity",
    label: "Humidity alert",
    exposure: "affected demand",
    icon: "M12 2C8 8 5 11 5 15a7 7 0 0 0 14 0c0-4-3-7-7-13zM9 15q0 3 3 3",
  },
};
export type Kind = keyof typeof kinds;
export function kindOf(type: string): Kind {
  if (type === "humidity-hold") return "humidity";
  return Object.hasOwn(kinds, type) ? (type as Kind) : "shortage";
}
export const decisionKind = (type: string) => ({
  kind: kindOf(type),
  ...kinds[kindOf(type)],
});
const icon = (path: string) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${path}"/></svg>`;
const shortDate = (iso: string) => dateLabel(iso).split(",")[0];
const packingBar = (now: number, projected: number, due: number) => {
  const width = (count: number) =>
    Math.min(100, Math.max(0, (100 * count) / Math.max(1, due)));
  return `<div class="capacity" aria-hidden="true"><span style="width:${width(now)}%"></span><span style="width:${width(projected - now)}%"></span><span style="width:${width(due - projected)}%"></span></div>`;
};
export const horizon = (p: Plan) =>
  shortDate(p.demand?.horizonEnd || addDays(p.asOf, p.horizonDays));
export function overview(p: Plan) {
  const t = p.totals,
    h = p.headline,
    end = horizon(p);
  const ahead = t.basketsPackableInHorizon - t.basketsPackableNow;
  const missing = t.basketsDue - t.basketsPackableInHorizon;
  const until = p.demand?.throughHorizon?.horizonEnd;
  const week = shortDate(addDays(p.asOf, 6));
  const period = until ? "Through " + shortDate(until) : "Demand projection";
  const cards = h
    ? [
        [
          "Unused stock",
          money(h.wasteValue),
          `${n(h.wasteUnits)} units at cost`,
        ],
        ["Excess purchases", money(h.unneededPoValue), "Open PO cash"],
        ["Late orders", money(h.valueAtRisk), "Full order sales"],
      ]
    : [];
  return `<div class="brief">
    <div class="brief-line">
      <div class="brief-title"><span>Basket demand through ${end}</span><span>${n(t.ordersPackable)} of ${n(t.ordersDue)} orders covered by ${end}</span></div>
      <div class="ready-count"><strong>${n(t.basketsPackableNow)}</strong> of ${n(t.basketsDue)} ready today</div>
      ${packingBar(t.basketsPackableNow, t.basketsPackableInHorizon, t.basketsDue)}
      <div class="legend"><span>Ready now <b>${n(t.basketsPackableNow)}</b></span><span>Expected later <b>${n(ahead)}</b></span><span>Short <b>${n(missing)}</b> (${money(t.valueAtRisk)})</span></div>
    </div>
    ${
      h
        ? `<div class="projection"><div class="brief-title"><span>Financial exposure</span><span>${period}</span></div>
      <dl class="headline" aria-label="Planning figures">${cards.map(([label, amount, hint]) => `<div><dt>${label}</dt><dd>${amount}<small>${hint}</small></dd></div>`).join("")}</dl>
      <p>Cost, cash and sales use different measures. Do not add them.</p></div>`
        : ""
    }
    </div>
    <div class="basis">${p.demand ? `${n(p.demand.openOrders)} ordered + ${n(p.demand.forecastNet)} forecast baskets through ${end}, including overdue demand. ` : ""}${h ? `Week through ${week}: ${n(h.basketsDueThisWeek)} baskets.` : ""} Picks exclude forecasts.</div>`;
}

export function basketRow(b: Basket) {
  const later = b.packableInHorizon - b.packableNow;
  const cause = b.bottleneck;
  const reason =
    cause?.reason === "humidity-hold"
      ? "Humidity hold"
      : cause?.reason === "late-inbound"
        ? "Late supply"
        : "Short";
  const status = cause
    ? reason + " · " + e(cause.name)
    : !b.basketsDue
      ? "No demand"
      : later > 0
        ? "Awaiting supply"
        : b.shortfall
          ? "Check stock"
          : "Ready";
  return `<details class="basket-card">
    <summary class="basket-row">
      <span class="product"><b>${e(b.name)}</b><small class="${b.shortfall ? "risk" : ""}">${status}</small></span>
      <span class="coverage">${packingBar(b.packableNow, b.packableInHorizon, b.basketsDue)}<span><b>${n(b.packableNow)}</b> / ${n(b.basketsDue)} ready</span></span>
      <span class="later"><span class="sr-only">Later </span>${n(later)}</span><span class="short ${b.shortfall ? "risk" : ""}"><span class="sr-only">Short </span>${n(b.shortfall)}</span>
      ${icon("M6 9l6 6 6-6")}
    </summary>
    <div class="recipe">
      <b>${e(b.productId)} · ${n(b.packableInHorizon)} covered by the end of the plan</b>
      ${cause ? `<p><b>Why this basket is short</b> · ${e(cause.detail)}</p>` : ""}
      <p>Shared stock is allocated once. Select a component to check eligible lots.</p>
      <div class="table-scroll"><table><thead><tr><th>Component</th><th>Per basket</th><th>Eligible</th><th>Inbound</th><th>Excluded</th></tr></thead>
      <tbody>${b.components
        .map(
          (c) =>
            `<tr><th><button data-lot="${e(c.componentId)}">${e(c.componentId)}</button></th><td>${n(c.qtyPerBasket)}</td><td>${n(c.eligibleNow)}</td><td>${n(c.inboundInHorizon)}</td><td>${
              c.excluded
                .filter((x) => x.qty)
                .map((x) => n(x.qty) + " " + e(x.reason))
                .join(", ") || "0"
            }</td></tr>`,
        )
        .join("")}</tbody></table></div>
    </div></details>`;
}

export function queueFilters(rows: Blocker[], filter: string) {
  return `<label class="sr-only" for="decision-filter">Decision type</label><select id="decision-filter"><option value="">All types (${rows.length})</option>${Object.entries(
    kinds,
  )
    .map(([id, k]) => {
      const count = rows.filter((b) => kindOf(b.type) === id).length;
      return count
        ? `<option value="${id}" ${filter === id ? "selected" : ""}>${k.name} (${count})</option>`
        : "";
    })
    .join("")}</select>`;
}

export const title = (b: Blocker) =>
  b.alertDate ? shortDate(b.alertDate) + " · " + e(b.title) : e(b.title);

export function queueRow(b: Blocker, i: number) {
  const k = decisionKind(b.type);
  const best = b.options.find((o) => o.recommended);
  const net = b.netValue ?? best?.netValue;
  return `<button class="blocker decision-${k.kind}" type="button" data-blocker="${e(b.issueUid)}">
    <span class="category">${icon(k.icon)}</span>
    <span class="blocker-info">
      <span class="queue-meta"><span>#${n(b.rank ?? i + 1)} · ${k.name}</span><span>${net != null ? money(net) + " net est." : money(b.valueAtRisk) + " exposed"}</span></span>
      <strong>${title(b)}</strong>
      <span class="suggestion">${e(best?.name || "Review options")}</span>
    </span>${icon("M9 6l6 6-6 6")}</button>`;
}

export function optionMetrics(o: Option, kind: Kind, plan?: Plan) {
  const rows = [
    ["Cost", money(o.costImpact)],
    [
      kind === "buying" ? "Cash saved" : "Value recovered",
      money(o.cashSaved ?? o.savedValue),
    ],
  ];
  if (o.cashDeferred != null)
    rows.push(["Cash deferred", money(o.cashDeferred)]);
  if (o.movedUnits != null || o.recoveredUnits != null)
    rows.push(["Units", n(o.movedUnits ?? o.recoveredUnits)]);
  if ((kind === "shortage" || kind === "humidity") && o.savedBaskets != null)
    rows.push([
      plan ? "Baskets gained by " + horizon(plan) : "Plan baskets gained",
      n(o.savedBaskets),
    ]);
  if (o.horizonBasketChange != null)
    rows.push([
      plan?.demand?.throughHorizon
        ? "Change by " + shortDate(plan.demand.throughHorizon.horizonEnd)
        : "Full horizon change",
      n(o.horizonBasketChange) + " baskets",
    ]);
  if (o.netValue != null) rows.push(["Estimated net", money(o.netValue)]);
  return `${o.tradeOff ? `<p class="notice warning">${e(o.tradeOff)}</p>` : ""}<dl>${rows.map(([key, value]) => `<div><dt>${key}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
}

export function evidence(b: BlockerDetail) {
  const lines = b.lines,
    lots = b.lots;
  if (lines?.length)
    return `<details><summary>Purchase receipts (${lines.length})</summary><div class="table-scroll"><table><thead><tr><th>Purchase order</th><th>Arrival</th><th>Ordered</th><th>Keep</th><th>Excess</th></tr></thead><tbody>${lines.map((r) => `<tr><th>${e(r.purchaseOrderId)}</th><td>${e(r.arrival)}</td><td>${n(r.quantity)}</td><td>${n(r.needed)}</td><td>${n(r.unneeded)}</td></tr>`).join("")}</tbody></table></div></details>`;
  if (lots?.length)
    return `<details><summary>Exposed lots (${lots.length})</summary><div class="table-scroll"><table><thead><tr><th>Lot</th><th>Expires</th><th>Unused units</th><th>Cost</th></tr></thead><tbody>${lots.map((r) => `<tr><th>${e(r.lotUid)}</th><td>${e(r.expirationDate)}</td><td>${n(r.units)}</td><td>${money(r.value)}</td></tr>`).join("")}</tbody></table></div></details>`;
  return "";
}
