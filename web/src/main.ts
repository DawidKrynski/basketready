import "./style.css";
import {
  overview,
  horizon,
  basketRow,
  decisionKind,
  kindOf,
  queueRow,
  queueFilters,
  optionMetrics,
  evidence,
  title,
} from "./dashboard";
import {
  api,
  ApiError,
  escape as e,
  number as n,
  money,
  dateLabel,
  dayLabel,
} from "./api";
import { graphMarkup, simulationMarkup, bindComparison } from "./charts";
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
let filter = "";
let queue: Blocker[] = [];
let requestedItem = "";
let returnIndex = 0;
let returnScroll = 0;

function renderOpportunity(rows: Blocker[]) {
  const best = rows
    .flatMap((b) =>
      b.options
        .filter((o) => o.recommended && (o.savedBaskets ?? 0) > 0)
        .map((o) => ({ b, o })),
    )
    .sort(
      (a, b) =>
        b.o.savedBaskets! - a.o.savedBaskets! ||
        (a.b.alertDate ?? "").localeCompare(b.b.alertDate ?? ""),
    )[0];
  const target = $("#opportunity");
  if (!best || !plan) {
    target.replaceChildren();
    return;
  }
  const { b, o } = best;
  target.innerHTML = `<div><strong>${e(o.name)}</strong>
    <span>${b.alertDate ? dateLabel(b.alertDate) + " · " : ""}Up to ${n(o.savedBaskets)} more baskets by ${horizon(plan)} · ${money(o.costImpact)} cost</span></div>
    <button class="primary" type="button">Review action</button>`;
  target.querySelector("button")!.onclick = (event) =>
    void openBlocker(b.issueUid, event.currentTarget as HTMLElement);
}

function renderQueue() {
  const rows = queue.filter((b) => b.status !== "closed");
  renderOpportunity(rows);
  if (!rows.some((b) => kindOf(b.type) === filter)) filter = "";
  $("#filters").innerHTML = queueFilters(rows, filter);
  const selector = $<HTMLSelectElement>("#decision-filter");
  const list = $("#queue");
  function showRows() {
    list.innerHTML =
      rows
        .map((b, i) =>
          !filter || kindOf(b.type) === filter ? queueRow(b, i) : "",
        )
        .join("") ||
      '<div class="empty"><h3>No open blockers</h3><p>No decisions are waiting for review.</p></div>';
    list.scrollTop = returnScroll;
  }
  selector.onchange = () => {
    filter = selector.value;
    returnScroll = 0;
    showRows();
  };
  showRows();
}

async function loadQueue(current: Plan, sequence: number) {
  queue = [...(current.decisions ?? current.blockers)];
  renderQueue();
  const total = current.decisionCounts?.total ?? queue.length;
  if (total <= queue.length) return;
  $("#queue-status").textContent = "Loading remaining decisions...";
  try {
    while (queue.length < total) {
      const page = await api<{
        planVersion: string;
        decisions: Blocker[];
        total: number;
      }>(
        "/decisions?asOf=" +
          encodeURIComponent(current.asOf) +
          "&offset=" +
          queue.length +
          "&limit=100",
      );
      if (sequence !== viewSequence) return;
      if (
        page.planVersion !== current.planVersion ||
        page.total !== total ||
        !page.decisions.length
      ) {
        decisionGate.invalidate();
        if (dialog.open && !busy) {
          panelVersion = undefined;
          dialog
            .querySelectorAll<HTMLButtonElement>("[data-decide]")
            .forEach((b) => (b.disabled = true));
          report(
            "The queue changed. Close this panel and refresh the plan.",
            "warning",
            "#decision-status",
          );
        }
        throw new Error("The queue changed. Refresh the plan before deciding.");
      }
      queue.push(...page.decisions);
    }
    const focused = document.activeElement?.closest<HTMLElement>(
      "[data-blocker], #decision-filter",
    );
    const list = $("#queue");
    returnScroll = list.scrollTop;
    renderQueue();
    if (focused) {
      const uid = focused.dataset.blocker;
      const next = uid
        ? Array.from(list.querySelectorAll<HTMLElement>("[data-blocker]")).find(
            (b) => b.dataset.blocker === uid,
          )
        : $("#decision-filter");
      next?.focus({ preventScroll: true });
    }
    $("#queue-status").textContent = "";
  } catch (error) {
    if (sequence === viewSequence)
      $("#queue-status").textContent = "Incomplete queue. " + errorText(error);
  }
}

function report(message: string, kind = "info", target = "#notice") {
  $(target).innerHTML = `<div class="notice ${kind}">${e(message)}</div>`;
  if (target === "#decision-status" && dialog.open) dialog.scrollTop = 0;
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
interface Summary {
  asOf: string;
  weather?: { source: string; stale: boolean };
  kpis: Record<
    string,
    {
      values: {
        label: string;
        value: number;
        details?: { rawValue: number; baseValue: number };
      }[];
    }
  >;
}
async function renderIndicators(current: Plan) {
  try {
    const data = await api<Summary>("/summary");
    if (plan !== current || data.asOf !== current.asOf) return;
    const suppliers = data.kpis.BR_SupplierOnTime?.values
      .flatMap(({ label, details }) =>
        details && details.baseValue > 0
          ? [{ label, rate: (100 * details.rawValue) / details.baseValue }]
          : [],
      )
      .sort((a, b) => a.rate - b.rate);
    const slowest = suppliers?.[0];
    const humidity = data.kpis.BR_CurrentHumidity?.values[0]?.value;
    const weather = data.weather;
    const source =
      weather?.source === "replay"
        ? "Weather replay"
        : weather?.source === "live"
          ? "Open-Meteo"
          : "Weather";
    const indicators = [
      slowest
        ? `<span>Lowest on-time rate · <b>${e(slowest.label)} ${n(slowest.rate)}%</b></span>`
        : "",
      humidity != null
        ? `<span>${source} · <b>${n(humidity)}% humidity${weather?.stale ? " (stale)" : ""}</b></span>`
        : "",
    ];
    $("#indicators").innerHTML = indicators.join("");
  } catch {
    if (plan === current)
      $("#indicators").textContent = "Supplier and weather KPIs unavailable";
  }
}
function renderOverview() {
  if (plan) {
    $("#overview").innerHTML = overview(plan);
    void renderIndicators(plan);
  }
}
async function refreshPlan(announce: boolean) {
  const revision = decisionGate.beginRefresh();
  $("#overview").setAttribute("aria-busy", "true");
  $<HTMLButtonElement>("#refresh").disabled = true;
  try {
    const refreshedPlan = await api<Plan>("/pack-plan");
    if (!decisionGate.acceptPlan(revision, refreshedPlan.planVersion))
      throw new Error(
        "A current plan version could not be verified. Refresh the plan before deciding.",
      );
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
  $("#workspace").innerHTML = `
    <div id="opportunity"></div>
    <div class="plan-layout">
      <section class="panel floor" aria-labelledby="baskets-heading">
        <div class="section-heading"><h2 id="baskets-heading">Basket readiness</h2><span class="muted">Through ${horizon(plan)}</span></div>
        <div class="basket-labels basket-row" aria-hidden="true"><span>Basket</span><span>Ready / demand</span><span>Later</span><span>Short</span></div>
        <div class="basket-grid">${plan.baskets.map(basketRow).join("") || '<div class="empty"><h3>No baskets due in this horizon</h3></div>'}</div>
        <p class="footnote">Expand a basket to check its components. Later includes expected supply. Short is demand still unfilled by ${horizon(plan)}.</p>
      </section>
      <aside class="blockers panel" aria-labelledby="blockers-heading">
        <div class="section-heading"><h2 id="blockers-heading">Decisions to review</h2><div id="filters"></div></div>
        <p class="muted">Ranked by estimated net benefit. Actions may overlap.</p>
        <div id="queue-status" role="status"></div>
        <div id="queue"></div>
      </aside>
    </div>
    <section id="simulation" class="panel simulation-panel" aria-label="Decision comparison"><p class="loading">Loading the packing outlook...</p></section>`;
  $("#queue").onclick = (event) => {
    const opener = (event.target as Element).closest<HTMLElement>(
      "[data-blocker]",
    );
    if (!opener) return;
    returnIndex = Array.from($("#queue").children).indexOf(opener);
    returnScroll = $("#queue").scrollTop;
    void openBlocker(opener.dataset.blocker!, opener);
  };
  $(".basket-grid").onclick = (event) => {
    const item = (event.target as Element).closest<HTMLElement>("[data-lot]")
      ?.dataset.lot;
    if (!item) return;
    requestedItem = item;
    view = "lots";
    void renderView();
    $("#item").focus();
    $<HTMLFormElement>("#lot-form").requestSubmit();
  };
  const queueLoaded = loadQueue(plan, sequence);
  try {
    const query = businessDate ? `?asOf=${businessDate}` : "?";
    const [without, withDecisions] = await Promise.all([
      api<Simulation>("/simulate" + query + "&policy=none"),
      api<Simulation>("/simulate" + query + "&policy=recommended"),
    ]);
    if (sequence === viewSequence) {
      $("#simulation").innerHTML = simulationMarkup(without, withDecisions);
      bindComparison($("#simulation"), without, withDecisions);
    }
  } catch (error) {
    if (sequence === viewSequence)
      $("#simulation").innerHTML =
        `<h2>Packing outlook unavailable</h2><p>${e(errorText(error))}</p>`;
  }
  await queueLoaded;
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
  dialog.scrollTop = 0;
  try {
    const version = plan?.planVersion;
    const query = businessDate ? `?asOf=${businessDate}` : "";
    panelResource =
      plan?.decisions !== undefined ? "/decisions/" : "/blockers/";
    let detail: BlockerDetail;
    try {
      detail = await api<BlockerDetail>(
        panelResource + encodeURIComponent(uid) + query,
      );
    } catch (error) {
      // The transition contract guarantees the old detail endpoint, not a new one.
      if (
        panelResource !== "/decisions/" ||
        !(error instanceof ApiError) ||
        error.status !== 404
      )
        throw error;
      detail = await api<BlockerDetail>(
        "/blockers/" + encodeURIComponent(uid) + query,
      );
    }
    detail.options ??= [];
    detail.affectedOrderList ??= [];
    if (sequence !== panelSequence || !dialog.open) return;
    panelVersion = decisionGate.canDecide(version) ? version : undefined;
    if (!panelVersion)
      report(
        "This plan needs a fresh inventory check. Close this panel and refresh the plan before making a decision.",
        "warning",
        "#decision-status",
      );
    $("#blocker-content").innerHTML =
      `<p class="decision-kind decision-${decisionKind(detail.type).kind}">${decisionKind(detail.type).label}</p><h2 id="blocker-title">${title(detail)}</h2><p class="panel-risk">${money(detail.valueAtRisk)} ${decisionKind(detail.type).exposure} ${detail.affectedOrders ? `<span>/ ${n(detail.affectedOrders)} orders</span>` : ""}</p><section><h3>What needs attention</h3><p>${e(detail.rootCause)}</p><p class="muted">${e(detail.impact)}</p></section>${evidence(detail)}<section><h3>Choose the next move</h3><p class="muted">The selected action updates the plan through the SCO workflow.</p><div class="options">${detail.options.map((o) => `<article class="option ${o.recommended ? "recommended" : ""}"><div class="option-label">Option ${e(o.option)} ${o.recommended ? '<span class="pill">Recommended</span>' : ""}</div><h4>${e(o.name)}</h4><p>${e(o.description)}</p>${optionMetrics(o, kindOf(detail.type), plan)}<button type="button" class="${o.recommended ? "primary" : ""}" data-decide="${e(o.option)}" aria-label="Decide: ${e(o.name)}" ${detail.status === "closed" || !panelVersion ? "disabled" : ""}>${detail.status === "closed" ? "Resolved" : "Decide " + e(o.option)}</button></article>`).join("")}</div></section><section><h3>Where the impact lands</h3><div id="graph-area"><p class="loading">Loading the impact flow...</p></div></section>${detail.affectedOrderList.length ? `<details><summary>Store order lines (${detail.affectedOrderList.length} shown, up to 50)</summary><div class="table-scroll" tabindex="0"><table><thead><tr><th>Order / store</th><th>Basket</th><th>Qty</th><th>Ship by</th><th>Value</th></tr></thead><tbody>${detail.affectedOrderList.map((o) => `<tr><th>${e(o.orderId)}<small>${e(o.customer)}</small></th><td>${e(o.basket)}</td><td>${n(o.qty)}</td><td>${e(o.requestedShipDate)}</td><td>${money(o.value)}</td></tr>`).join("")}</tbody></table></div></details>` : ""}<div class="native-links"><a href="/csp/sys/exp/%25CSP.UI.Portal.SQL.Home.zen?$NAMESPACE=SC" target="_blank" rel="noopener">SCO issue in Management Portal</a><a href="/csp/sc/EnsPortal.MessageViewer.zen?$NAMESPACE=SC" target="_blank" rel="noopener">Find analysis Visual Trace</a></div><p class="footnote">Issue UID: <code>${e(uid)}</code>. In the portal, find this UID in SC_Data.Issue. In the message viewer, filter the analysis request by issueId, then open its session Visual Trace.</p>`;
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
  const before = plan;
  const chosen = queue
    .find((b) => b.issueUid === uid)
    ?.options.find((o) => o.option === option);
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
      if (queue.some((b) => b.issueUid === uid))
        await openBlocker(uid, undefined, true);
      else {
        const measures = [
          [
            "Ready today",
            n(before?.totals.basketsPackableNow),
            n(plan?.totals.basketsPackableNow),
          ],
          [
            "Unfilled demand",
            money(before?.totals.valueAtRisk),
            money(plan?.totals.valueAtRisk),
          ],
          ...(before?.headline && plan?.headline
            ? [
                [
                  "Unused stock at cost",
                  money(before.headline.wasteValue),
                  money(plan.headline.wasteValue),
                ],
                [
                  "Excess purchases",
                  money(before.headline.unneededPoValue),
                  money(plan.headline.unneededPoValue),
                ],
                [
                  "Late order sales",
                  money(before.headline.valueAtRisk),
                  money(plan.headline.valueAtRisk),
                ],
              ]
            : []),
        ];
        $("#blocker-content").innerHTML =
          `<h2 id="blocker-title">Decision completed</h2>
          <p>${e(chosen?.name)}</p>
          <div class="table-scroll"><table><caption>Updated plan estimates</caption><thead><tr><th>Measure</th><th>Before</th><th>After</th></tr></thead>
          <tbody>${measures.map(([label, old, updated]) => `<tr><th>${label}</th><td>${old}</td><td>${updated === old ? updated : "<b>" + updated + "</b>"}</td></tr>`).join("")}</tbody></table></div>`;
        dialog.scrollTop = 0;
      }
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
        picks.lines.length
          ? `<div class="pick-tools">
          <label>Find picks <input type="search" id="pick-search" placeholder="Component, lot or order"/></label>
          <label>Zone <select id="pick-zone"><option value="">All zones</option>${zones.map((zone, i) => `<option value="${i}">${e(zone || "Unassigned zone")}</option>`).join("")}</select></label>
          <span id="pick-count" role="status"></span>
        </div>`
          : ""
      }${
        zones
          .map(
            (zone) =>
              `<section class="zone"><h3>${e(zone || "Unassigned zone")}</h3><div class="table-scroll" tabindex="0"><table><thead><tr><th scope="col">Picked</th><th scope="col">Component / lot</th><th scope="col">Quantity</th><th scope="col">Basket</th><th scope="col">Order / line</th></tr></thead><tbody>${picks.lines
                .filter((l) => l.zone === zone)
                .map(
                  (l) =>
                    `<tr data-component="${e(l.componentId)}"><td><input type="checkbox" aria-label="Picked ${e(l.componentName)} for ${e(l.salesOrderLineId)}"/></td><th scope="row">${e(l.componentName)}<small>${e(l.componentId)} · ${e(l.lotNumber)}</small></th><td class="qty">${n(l.qty)}</td><td>${e(l.basketProductId)}</td><td>${e(l.salesOrderId)}<small>${e(l.salesOrderLineId)}</small></td></tr>`,
                )
                .join("")}</tbody></table></div></section>`,
          )
          .join("") ||
        '<div class="empty"><h3>No eligible picks for today</h3><p>No physical pick lines are available. Review stock and pending decisions in the plan.</p></div>'
      }<p class="footnote">Printing includes visible lines only. Checkmarks are temporary. They do not post stock movements. Plan version: ${e(picks.planVersion)}</p></section>`;
    $("#print").addEventListener("click", () => window.print());
    if (!picks.lines.length) return;
    const search = $<HTMLInputElement>("#pick-search");
    const zoneSelect = $<HTMLSelectElement>("#pick-zone");
    const groups = Array.from(
      document.querySelectorAll<HTMLElement>(".zone"),
      (section) => ({
        section,
        rows: Array.from(section.querySelectorAll("tbody tr"), (row) => ({
          row: row as HTMLElement,
          text: (
            row.getAttribute("data-component") +
            " " +
            row.textContent
          ).toLowerCase(),
          picked: row.querySelector("input")!,
        })),
      }),
    );
    function updatePicks() {
      const term = search.value.toLowerCase().trim();
      let count = 0,
        checked = 0;
      groups.forEach(({ section, rows }, index) => {
        let visible = false;
        const matchingZone =
          !zoneSelect.value || zoneSelect.value === String(index);
        for (const { row, text, picked } of rows) {
          row.hidden = !matchingZone || !text.includes(term);
          if (!row.hidden) {
            visible = true;
            count++;
            if (picked.checked) checked++;
          }
        }
        section.hidden = !visible;
      });
      $("#pick-count").textContent =
        `${n(checked)} of ${n(count)} visible lines picked`;
      $<HTMLButtonElement>("#print").disabled = !count;
    }
    search.oninput = updatePicks;
    $(".pick-list").onchange = updatePicks;
    updatePicks();
  } catch (error) {
    if (sequence === viewSequence)
      $("#workspace").innerHTML =
        `<section class="panel"><h2>Pick list unavailable</h2><p>${e(errorText(error))}</p><p>Use Refresh to try again.</p></section>`;
  }
}

function renderLotForm() {
  $("#workspace").innerHTML =
    `<section class="panel lot-panel"><p class="eyebrow">OLDEST GOOD STOCK FIRST</p><h2>Find the next lot to pick</h2><p>Skips expired stock, lots expiring within 21 days, humidity holds, and stock with no available quantity. Available quantities exclude reservations and recorded removals.</p><form id="lot-form"><label for="item">Component ID</label><div class="lot-controls"><input id="item" name="item" value="${e(requestedItem || "PART004")}" required maxlength="64" autocomplete="off" spellcheck="false"/><button class="primary" type="submit">Find eligible lot</button></div><p class="footnote">For example: PART004 / Gingerbread Cookies (10 ct)</p></form><div id="lot-result" aria-live="polite"></div></section>`;
  requestedItem = "";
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
  const buttons = document.querySelectorAll<HTMLElement>("[data-blocker]");
  const fallback = returnFocus?.classList.contains("primary")
    ? $("#opportunity button")
    : buttons[Math.min(returnIndex, buttons.length - 1)];
  const target = returnFocus?.isConnected
    ? returnFocus
    : (fallback ?? $("#decision-filter") ?? $("#refresh"));
  target.focus({ preventScroll: true });
});
if (__FIXTURES__) $("#logout").hidden = true;
void loadPlan().catch(() => {});
