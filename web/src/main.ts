import "./style.css";
import {
  api,
  ApiError,
  escape as e,
  number as n,
  money,
  dateLabel,
  dayLabel,
  addDays,
} from "./api";
import { graphMarkup, simulationMarkup } from "./charts";
import { DecisionGate } from "./decision-gate";
import { createPlanRefresh } from "./plan-refresh";
import type {
  Plan,
  Blocker,
  BlockerDetail,
  PickList,
  Graph,
  Simulation,
  Decision,
  Lots,
  NextLot,
} from "./types";

const $ = <T extends HTMLElement = HTMLElement>(selector: string) =>
  document.querySelector<T>(selector)!;
const dialog = $<HTMLDialogElement>("#blocker-dialog");
let plan: Plan | undefined;
let businessDate: string | undefined;
let view = "plan";
let busy = false;
const decisionGate = new DecisionGate();
let panelSequence = 0;
let viewSequence = 0;
const loadPlan = createPlanRefresh(refreshPlan);
let selectedUid: string | undefined;
let panelVersion: string | undefined;
let panelResource = "/blockers/";
let returnFocus: HTMLElement | null = null;
const reasons: Record<string, string> = {
  "late-inbound": "Fresh stock arrives too late",
  "humidity-hold": "Stock is on humidity hold",
  "shelf-life": "Too little shelf life left",
  "component-shortage": "Not enough usable stock",
  "no-stock": "No usable stock",
  expired: "Stock has expired",
};

const decisionKinds: Record<string, { kind: string; label: string }> = {
  shortage: { kind: "shortage", label: "Not enough to pack" },
  waste: { kind: "waste", label: "Will expire before it ships" },
  buying: { kind: "buying", label: "Order arrives when we cannot use it" },
  humidity: { kind: "humidity", label: "Damp warehouse" },
};
function decisionKind(type: string) {
  return decisionKinds[type] || decisionKinds[type === "humidity-hold" ? "humidity" : "shortage"];
}
function decisions(): Blocker[] { return plan?.decisions ?? plan?.blockers ?? []; }
function basketAvailability(b: Plan["baskets"][number]) {
  if (!b.basketsDue) return "No baskets due";
  if (b.packableNow >= b.basketsDue) return "All components available";
  if (b.packableInHorizon >= b.basketsDue) return "Waiting for usable stock";
  return "Review stock and inbound deliveries";
}

function report(message: string, kind = "info", target = "#notice") {
  $(target).innerHTML = `<div class="notice ${kind}">${e(message)}</div>`;
  if (target === "#decision-status" && dialog.open)
    $(target).scrollIntoView({ block: "nearest" });
}
function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 401)
    return "Your IRIS session needs authentication. Sign in to IRIS and refresh this page.";
  return error instanceof Error
    ? error.message
    : "The request could not be completed.";
}
function renderClock() {
  $("#clock").innerHTML =
    `${plan?.planDate && plan?.snapshotDate ? `${dayLabel(plan.planDate)} - data as of ${dayLabel(plan.snapshotDate)} close` : businessDate ? `<time datetime="${e(businessDate)}">${dateLabel(businessDate)}</time>` : "Business date unavailable"} <span class="clock-tag">${__FIXTURES__ ? "Fixture review / demo clock" : __DEMO_CLOCK__ ? "Demo business clock" : "Business clock"}</span>`;
}
function renderOverview() {
  if (!plan) return;
  const t = plan.totals;
  const h = plan.headline;
  const headline = h ? `<dl class="headline" aria-label="Monday priorities">${[
    ["Ready to pack today", n(h.packReadyToday)], ["Baskets due this week", n(h.basketsDueThisWeek)],
    ["Will expire unused", money(h.wasteValue)], ["Open POs not needed yet", money(h.unneededPoValue)],
    ["Value at risk", money(h.valueAtRisk)],
  ].map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join("")}</dl>` : "";
  $("#overview").innerHTML =
    `${headline}<div class="brief"><p class="brief-line">Today you can pack <strong>${n(t.basketsPackableNow)}</strong> of <strong>${n(t.basketsDue)}</strong> baskets due. <span class="risk">${money(t.valueAtRisk)} at risk.</span></p><div class="brief-bottom"><span>Orders due through <strong>${dateLabel(addDays(businessDate || plan.asOf, plan.horizonDays))}</strong>, including overdue orders</span><span><strong>${n(t.ordersPackable)}</strong> of ${n(t.ordersDue)} orders packable</span></div><div class="capacity" role="img" aria-label="${n(t.basketsPackableNow)} of ${n(t.basketsDue)} baskets packable now"><span style="width:${Math.min(100, (100 * t.basketsPackableNow) / Math.max(1, t.basketsDue))}%"></span></div></div>`;
}
async function refreshPlan(announce: boolean) {
  const revision = decisionGate.beginRefresh();
  $("#overview").setAttribute("aria-busy", "true");
  $<HTMLButtonElement>("#refresh").disabled = true;
  try {
    const refreshedPlan = await api<Plan>("/pack-plan");
    if (!decisionGate.acceptPlan(revision, refreshedPlan.planVersion))
      throw new Error("A current plan version could not be verified. Refresh the plan before deciding.");
    plan = refreshedPlan;
    businessDate = plan.planDate || plan.asOf;
    renderClock();
    renderOverview();
    await renderView();
    if (announce)
      report("Plan refreshed from the current inventory and orders.");
  } catch (error) {
    decisionGate.invalidate();
    // An older backend still offers lot lookup and BI. Never replace live data with fixtures.
    try {
      const summary = await api<{ asOf: string }>("/summary");
      businessDate = summary.asOf;
    } catch {
      /* Preserve the original plan error. */
    }
    renderClock();
    report(
      `Packing plan unavailable: ${errorText(error)}${plan ? " The visible plan is the last loaded version; refresh before deciding." : " Lot lookup and the native dashboard are still available."}`,
      "error",
    );
    if (!plan) {
      $("#overview").innerHTML =
        '<div class="brief"><h2>Connect the packing plan</h2><p>The packing endpoint is not available on this instance yet. No sample quantities are shown in live mode.</p></div>';
      await renderView();
    }
    throw error;
  } finally {
    $("#overview").setAttribute("aria-busy", "false");
    $<HTMLButtonElement>("#refresh").disabled = false;
  }
}

async function renderView() {
  const sequence = ++viewSequence;
  document
    .querySelectorAll<HTMLButtonElement>("[data-view]")
    .forEach((button) =>
      button.setAttribute("aria-pressed", String(button.dataset.view === view)),
    );
  if (view === "lots") {
    renderLotForm();
    return;
  }
  if (view === "pick") {
    await renderPick(sequence);
    return;
  }
  if (!plan) {
    $("#workspace").innerHTML =
      '<section class="panel"><h2>While the plan is connecting</h2><p>Use Lot lookup to find the oldest eligible stock, or open the native IRIS BI dashboard below.</p></section>';
    return;
  }
  const blockers = decisions()
    .filter((b) => b.status !== "closed")
    .sort((a, b) => b.valueAtRisk - a.valueAtRisk);
  $("#workspace").innerHTML =
    `<div class="plan-layout"><section aria-labelledby="baskets-heading"><div class="section-heading"><div><p class="eyebrow">ON THE PACKING FLOOR</p><h2 id="baskets-heading">Baskets on the plan</h2></div><span class="muted">${plan.horizonDays}-day horizon</span></div><div class="basket-grid">${plan.baskets.map((b) => `<article class="basket-card ${b.packableNow >= b.basketsDue ? "ready" : ""}"><div class="basket-label"><span>${e(b.productId)}</span><span>${b.packableNow >= b.basketsDue ? "Ready to pack" : `${n(b.basketsDue)} due`}</span></div><h3>${e(b.name)}</h3><div class="basket-now"><strong>${n(b.packableNow)}</strong><span>packable now</span></div><dl class="basket-metrics"><div><dt>Due</dt><dd>${n(b.basketsDue)}</dd></div><div><dt>In horizon</dt><dd>${n(b.packableInHorizon)}</dd></div><div><dt>Shortfall</dt><dd class="${b.shortfall ? "risk" : ""}">${n(b.shortfall)}</dd></div></dl>${b.bottleneck ? `<div class="bottleneck"><strong>${e(b.bottleneck.name)}</strong><p>${e(reasons[b.bottleneck.reason] || b.bottleneck.reason.replaceAll("-", " "))}</p><details><summary>Why this basket is short</summary><p>${e(b.bottleneck.detail)}</p></details></div>` : `<div class="bottleneck"><strong>${basketAvailability(b)}</strong><p>${b.packableNow >= b.basketsDue ? "Start with the oldest eligible lots." : "Horizon quantities include expected receipts, not just stock on hand."}</p></div>`}</article>`).join("") || '<div class="empty"><h3>No baskets due in this horizon</h3><p>Review stock and buying decisions while there is no packing demand.</p></div>'}</div><p class="footnote">Shortfall is what remains unfilled at the end of the horizon. Shared components are allocated once, in order priority.</p></section><aside class="blockers panel" aria-labelledby="blockers-heading"><p class="eyebrow">SAM'S NEXT MOVES</p><h2 id="blockers-heading">Decisions to review</h2><p class="muted">Highest value at risk first. Review the cause, then choose an action.</p>${blockers.length ? blockers.map((b, i) => `<button class="blocker decision-${decisionKind(b.type).kind}" type="button" data-blocker="${e(b.issueUid)}"><span class="blocker-rank">${String(i + 1).padStart(2, "0")}</span><span class="blocker-info"><span class="decision-kind">${decisionKind(b.type).label}</span><strong>${e(b.title)}</strong><span>${n(b.affectedOrders)} orders / ${(b.affectedBaskets || []).length} basket ${(b.affectedBaskets || []).length === 1 ? "type" : "types"}</span><span class="blocker-value">${money(b.valueAtRisk)} at risk</span><span class="review-label">Review options</span></span></button>`).join("") : '<div class="empty"><h3>No open blockers</h3><p>The current plan has no decisions waiting for you.</p></div>'}<p class="footnote">Decision impacts can overlap. The total above comes from the packing plan.</p></aside></div><section id="simulation" class="panel simulation-panel" aria-label="Decision comparison"><p class="loading">Loading the Christmas outlook...</p></section>`;
  document
    .querySelectorAll<HTMLButtonElement>("[data-blocker]")
    .forEach((b) =>
      b.addEventListener(
        "click",
        () => void openBlocker(b.dataset.blocker!, b),
      ),
    );
  try {
    const query = businessDate ? `?asOf=${businessDate}` : "?";
    const [without, withDecisions] = await Promise.all([
      api<Simulation>("/simulate" + query + "&policy=none"),
      api<Simulation>("/simulate" + query + "&policy=recommended"),
    ]);
    if (sequence === viewSequence)
      $("#simulation").innerHTML = simulationMarkup(without, withDecisions);
  } catch (error) {
    if (sequence === viewSequence)
      $("#simulation").innerHTML =
        `<h2>Christmas outlook unavailable</h2><p>${e(errorText(error))}</p>`;
  }
}

async function openBlocker(
  uid: string,
  opener?: HTMLElement,
  preserveStatus = false,
) {
  const sequence = ++panelSequence;
  selectedUid = uid;
  panelVersion = undefined;
  if (opener) returnFocus = opener;
  if (!preserveStatus) $("#decision-status").replaceChildren();
  $("#blocker-content").innerHTML =
    '<h2 id="blocker-title">Loading blocker...</h2><p class="loading">Checking the cause and available options...</p>';
  if (!dialog.open) dialog.showModal();
  try {
    const version = plan?.planVersion;
    const query = businessDate ? `?asOf=${businessDate}` : "";
    panelResource = plan?.decisions !== undefined ? "/decisions/" : "/blockers/";
    let detail: BlockerDetail;
    try {
      detail = await api<BlockerDetail>(panelResource + encodeURIComponent(uid) + query);
    } catch (error) {
      // The transition contract guarantees the old detail endpoint, not a new one.
      if (panelResource !== "/decisions/" || !(error instanceof ApiError) || error.status !== 404) throw error;
      detail = await api<BlockerDetail>("/blockers/" + encodeURIComponent(uid) + query);
    }
    detail.options ??= [];
    detail.affectedOrderList ??= [];
    if (sequence !== panelSequence || !dialog.open) return;
    panelVersion = decisionGate.canDecide(version) ? version : undefined;
    if (!panelVersion)
      report("This plan needs a fresh inventory check. Close this panel and refresh the plan before making a decision.", "warning", "#decision-status");
    $("#blocker-content").innerHTML =
      `<p class="decision-kind decision-${decisionKind(detail.type).kind}">${decisionKind(detail.type).label}</p><h2 id="blocker-title">${e(detail.title)}</h2><p class="panel-risk">${money(detail.valueAtRisk)} at risk <span>/ ${n(detail.affectedOrders)} orders</span></p><section><h3>What needs attention</h3><p>${e(detail.rootCause)}</p><p class="muted">${e(detail.impact)}</p></section><section><h3>Where the impact lands</h3><div id="graph-area"><p class="loading">Loading the impact flow...</p></div></section><section><h3>Choose the next move</h3><p class="muted">The selected action updates the plan through the SCO workflow.</p><div class="options">${detail.options.map((o) => `<article class="option ${o.recommended ? "recommended" : ""}"><div class="option-label">Option ${e(o.option)} ${o.recommended ? '<span class="pill">Recommended</span>' : ""}</div><h4>${e(o.name)}</h4><p>${e(o.description)}</p><dl><div><dt>Cost</dt><dd>${money(o.costImpact)}</dd></div><div><dt>Value recovered</dt><dd>${money(o.savedValue)}</dd></div>${o.savedBaskets !== undefined ? `<div><dt>Baskets recovered</dt><dd>${n(o.savedBaskets)}</dd></div>` : ""}</dl><button type="button" class="primary" data-decide="${e(o.option)}" aria-label="Decide: ${e(o.name)}" ${detail.status === "closed" || !panelVersion ? "disabled" : ""}>${detail.status === "closed" ? "Resolved" : "Decide"}</button></article>`).join("")}</div></section><details><summary>Orders affected (${detail.affectedOrderList.length} shown, up to 50)</summary><div class="table-scroll" tabindex="0"><table><thead><tr><th>Order / store</th><th>Basket</th><th>Qty</th><th>Ship by</th><th>Value</th></tr></thead><tbody>${detail.affectedOrderList.map((o) => `<tr><th>${e(o.orderId)}<small>${e(o.customer)}</small></th><td>${e(o.basket)}</td><td>${n(o.qty)}</td><td>${e(o.requestedShipDate)}</td><td>${money(o.value)}</td></tr>`).join("")}</tbody></table></div></details><div class="native-links"><a href="/csp/sys/exp/%25CSP.UI.Portal.SQL.Home.zen?$NAMESPACE=SC" target="_blank" rel="noopener">SCO issue in Management Portal</a><a href="/csp/sc/EnsPortal.MessageViewer.zen?$NAMESPACE=SC" target="_blank" rel="noopener">Find analysis Visual Trace</a></div><p class="footnote">Issue UID: <code>${e(uid)}</code>. In the portal, find this UID in SC_Data.Issue. In the message viewer, filter the analysis request by issueId, then open its session Visual Trace.</p>`;
    document
      .querySelectorAll<HTMLButtonElement>("[data-decide]")
      .forEach((button) =>
        button.addEventListener(
          "click",
          () => void decide(uid, button.dataset.decide!),
        ),
      );
    // A failed graph must not hide the available workflow options.
    try {
      const graph = await api<Graph>(
        "/graph?issueUid=" +
          encodeURIComponent(uid) +
          (businessDate ? "&asOf=" + businessDate : ""),
      );
      if (sequence === panelSequence && dialog.open)
        $("#graph-area").innerHTML = graphMarkup(graph);
    } catch (error) {
      if (sequence === panelSequence && dialog.open)
        $("#graph-area").innerHTML =
          `<p class="notice error">Impact flow unavailable: ${e(errorText(error))}</p>`;
    }
  } catch (error) {
    if (sequence === panelSequence)
      $("#blocker-content").innerHTML =
        `<h2 id="blocker-title">Unable to open blocker</h2><p>${e(errorText(error))}</p><button id="retry-blocker" type="button">Retry blocker</button>`;
    $("#retry-blocker")?.addEventListener("click", () => void openBlocker(uid));
  }
}

async function decide(uid: string, option: string) {
  if (busy || !decisionGate.beginDecision(panelVersion)) return;
  busy = true;
  $<HTMLButtonElement>("#close-dialog").disabled = true;
  document
    .querySelectorAll<HTMLButtonElement>("[data-decide]")
    .forEach((button) => (button.disabled = true));
  report("Saving your decision...", "info", "#decision-status");
  try {
    const result = await api<Decision>(
      panelResource +
        encodeURIComponent(uid) +
        "/decide" +
        (businessDate ? "?asOf=" + businessDate : ""),
      { option, planVersion: panelVersion },
    );
    const message = `Decision ${result.option} ${result.replayed ? "already recorded" : "recorded"}. Status: ${result.status}. ${n(result.reservations)} reservations, ${n(result.pickListLines)} pick-list lines.`;
    report(message, "success", "#decision-status");
    report(message, "success");
    try {
      await loadPlan(false, true);
    } catch {
      report(
        message +
          " The refresh failed. Refresh the plan before making another decision.",
        "error",
        "#decision-status",
      );
      return;
    }
    if (dialog.open && selectedUid === uid) {
      if (decisions().some(b => b.issueUid === uid)) await openBlocker(uid, undefined, true);
      else $("#blocker-content").innerHTML = '<h2 id="blocker-title">Decision completed</h2><p>The current plan no longer needs this decision. Close this panel to review the remaining work.</p>';
    }
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      panelVersion = undefined;
      const message =
        "The plan changed while you were reviewing it. We reloaded the plan and options; review the new numbers and choose again.";
      try {
        await loadPlan(false, true);
        if (dialog.open && selectedUid === uid)
          await openBlocker(uid, undefined, true);
        report(message, "warning", "#decision-status");
        report(message, "warning");
      } catch {
        report(
          "The plan changed and could not be reloaded. Close this panel and refresh before trying again.",
          "error",
          "#decision-status",
        );
      }
    } else {
      // Do not silently retry a write after an uncertain network result.
      panelVersion = undefined;
      report(
        `Could not confirm the decision: ${errorText(error)} Close this panel and refresh the plan to check its status.`,
        "error",
        "#decision-status",
      );
    }
  } finally {
    busy = false;
    $<HTMLButtonElement>("#close-dialog").disabled = false;
  }
}

async function renderPick(sequence: number) {
  $("#workspace").innerHTML =
    '<section class="panel"><h2>Today\'s pick list</h2><p class="loading">Loading reserved lots...</p></section>';
  try {
    const picks = await api<PickList>(
      "/pick-list" + (businessDate ? "?asOf=" + businessDate : ""),
    );
    if (sequence !== viewSequence) return;
    const zones = [...new Set(picks.lines.map((l) => l.zone))].sort();
    $("#workspace").innerHTML =
      `<section class="panel pick-list"><div class="section-heading"><div><p class="eyebrow">TAKE TO THE FLOOR</p><h2>Today's pick list</h2><p>${businessDate ? dateLabel(businessDate) : "Current business date"} / ${n(picks.lines.length)} lines</p></div><button id="print" type="button" class="primary" ${picks.lines.length ? "" : "disabled"}>Print pick list</button></div>${plan && picks.planVersion !== plan.planVersion ? '<p class="notice warning">The pick list is newer than the visible plan. Refresh the plan to align both versions.</p>' : ""}${
        zones
          .map(
            (zone) =>
              `<section class="zone"><h3>${e(zone || "Unassigned zone")}</h3><div class="table-scroll" tabindex="0"><table><thead><tr><th scope="col">Picked</th><th scope="col">Component / lot</th><th scope="col">Quantity</th><th scope="col">Basket</th><th scope="col">Order / line</th></tr></thead><tbody>${picks.lines
                .filter((l) => l.zone === zone)
                .map(
                  (l) =>
                    `<tr><td><input type="checkbox" aria-label="Picked ${e(l.componentName)} for ${e(l.salesOrderLineId)}"/></td><th scope="row">${e(l.componentName)}<small>${e(l.lotNumber)}</small></th><td class="qty">${n(l.qty)}</td><td>${e(l.basketProductId)}</td><td>${e(l.salesOrderId)}<small>${e(l.salesOrderLineId)}</small></td></tr>`,
                )
                .join("")}</tbody></table></div></section>`,
          )
          .join("") ||
        '<div class="empty"><h3>No eligible picks for today</h3><p>No physical pick lines are available. Review stock and pending decisions in the plan.</p></div>'
      }<p class="footnote">Checkmarks are a temporary checklist on this screen. They do not post stock movements. Plan version: ${e(picks.planVersion)}</p></section>`;
    $("#print").addEventListener("click", () => window.print());
  } catch (error) {
    if (sequence === viewSequence)
      $("#workspace").innerHTML =
        `<section class="panel"><h2>Pick list unavailable</h2><p>${e(errorText(error))}</p><p>Use Refresh to try again.</p></section>`;
  }
}

function renderLotForm() {
  $("#workspace").innerHTML =
    `<section class="panel lot-panel"><p class="eyebrow">OLDEST GOOD STOCK FIRST</p><h2>Find the next lot to pick</h2><p>Skips expired stock, lots expiring within 21 days, humidity holds, and stock with no available quantity. Available quantities exclude reservations and recorded removals.</p><form id="lot-form"><label for="item">Component ID</label><div class="lot-controls"><input id="item" name="item" value="PART004" required maxlength="64" autocomplete="off" spellcheck="false"/><button class="primary" type="submit">Find eligible lot</button></div><p class="footnote">For example: PART004 / Gingerbread Cookies (10 ct)</p></form><div id="lot-result" aria-live="polite"></div></section>`;
  $("#lot-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const item = $<HTMLInputElement>("#item").value.trim().toUpperCase();
    const sequence = viewSequence;
    const button = $<HTMLButtonElement>("#lot-form button");
    button.disabled = true;
    $("#lot-result").innerHTML =
      '<p class="loading">Checking stock and shelf life...</p>';
    try {
      const query =
        "?item=" +
        encodeURIComponent(item) +
        (businessDate ? "&asOf=" + businessDate : "") +
        "&minDays=21";
      const [lots, selected] = await Promise.all([
        api<Lots>("/lots" + query),
        api<NextLot>("/lots/next" + query).catch((error) => {
          if (error instanceof ApiError && error.status === 404) return null;
          throw error;
        }),
      ]);
      if (sequence !== viewSequence) return;
      const lot = selected?.lot;
      $("#lot-result").innerHTML =
        `<div class="lot-answer ${lot ? "success" : "warning"}"><h3>${lot ? "Pick " + e(lot.lotNumber) : "No eligible lot available"}</h3>${lot ? `<p><strong>${n(lot.available)}</strong> available / expires <strong>${e(lot.expirationDate)}</strong> / ${n(lot.daysLeft!)} days left</p><p>${e(lot.locationId)}</p>` : "<p>Check the excluded lots below before promising stock.</p>"}<p class="footnote">Business date: ${e(lots.asOf)} / minimum shelf life: more than ${lots.minDays} days</p></div><div class="table-scroll" tabindex="0"><table><caption>Lots in expiry order</caption><thead><tr><th>Lot</th><th>Expires</th><th>Available</th><th>Eligibility</th></tr></thead><tbody>${lots.lots.map((l) => `<tr><th>${e(l.lotNumber)}</th><td>${e(l.expirationDate || "Unknown")}</td><td>${n(l.available)}</td><td>${e(l.eligible ? "Eligible" : l.reason)}</td></tr>`).join("")}</tbody></table></div>`;
    } catch (error) {
      if (sequence === viewSequence)
        $("#lot-result").innerHTML =
          `<p class="notice error">${e(errorText(error))}</p>`;
    } finally {
      if (sequence === viewSequence) button.disabled = false;
    }
  });
}

function setTheme(dark: boolean) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("#theme").textContent = dark ? "Light theme" : "Dark theme";
  $("#theme").setAttribute(
    "aria-label",
    `Switch to ${dark ? "light" : "dark"} theme`,
  );
}
let theme: string | null = null;
try {
  theme = localStorage.getItem("br-theme");
} catch {
  /* Private browsing can disable storage. */
}
setTheme(
  theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches,
);
$("#theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme !== "dark";
  setTheme(dark);
  try {
    localStorage.setItem("br-theme", dark ? "dark" : "light");
  } catch {
    /* Theme still works without persistence. */
  }
});
$("#refresh").addEventListener(
  "click",
  () => void loadPlan(true).catch(() => {}),
);
document.querySelectorAll<HTMLButtonElement>("[data-view]").forEach((button) =>
  button.addEventListener("click", () => {
    view = button.dataset.view!;
    void renderView();
  }),
);
$("#close-dialog").addEventListener("click", () => dialog.close());
dialog.addEventListener("cancel", (event) => {
  if (busy) event.preventDefault();
});
dialog.addEventListener("close", () => {
  ++panelSequence;
  selectedUid = undefined;
  if (returnFocus?.isConnected) returnFocus.focus();
  else $("#refresh").focus();
});
if (__FIXTURES__) $("#logout").hidden = true;
void loadPlan().catch(() => {});
