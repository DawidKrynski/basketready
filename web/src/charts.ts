import { escape as e, number, money, dateLabel } from "./api";
import type { Graph, Simulation } from "./types";

export function graphMarkup(source: Graph): string {
  if (!source.nodes.length)
    return "<p>No impact links are available for this decision.</p>";
  // Keep the drawing readable; the full set of links remains in the text view.
  const graph: Graph = { ...source, nodes: [], edges: [] };
  const ids = new Map<string, string>();
  for (const type of [
    "shipment",
    "component",
    "basket",
    "order",
    "value",
  ] as const) {
    const nodes = source.nodes.filter((n) => n.type === type);
    const visible = nodes.length > 4 ? nodes.slice(0, 3) : nodes;
    graph.nodes.push(...visible);
    visible.forEach((n) => ids.set(n.id, n.id));
    if (visible.length < nodes.length) {
      const rest = nodes.slice(3),
        id = `group-${type}`;
      rest.forEach((n) => ids.set(n.id, id));
      graph.nodes.push({
        id,
        type,
        label: `${rest.length} more ${type === "order" ? "entries" : type + "s"}`,
        value: rest.reduce((sum, n) => sum + n.value, 0),
      });
    }
  }
  const seen = new Set<string>();
  for (const edge of source.edges) {
    const from = ids.get(edge.from),
      to = ids.get(edge.to),
      key = from + ":" + to;
    if (from && to && !seen.has(key)) {
      graph.edges.push({ ...edge, from, to });
      seen.add(key);
    }
  }
  const types = (
    ["shipment", "component", "basket", "order", "value"] as const
  ).filter((type) => graph.nodes.some((node) => node.type === type));
  const width = types.length * 220 - 20;
  const maxRows = Math.max(
    1,
    ...types.map((t) => graph.nodes.filter((n) => n.type === t).length),
  );
  const height = Math.max(135, maxRows * 76 + 50);
  const positions = new Map<string, { x: number; y: number }>();
  for (const [col, type] of types.entries()) {
    const nodes = graph.nodes.filter((n) => n.type === type);
    nodes.forEach((n, row) =>
      positions.set(n.id, {
        x: col * 220 + 10,
        y: 42 + ((row + 0.5) * (height - 50)) / nodes.length - 32,
      }),
    );
  }
  const edges = graph.edges
    .map((edge) => {
      const a = positions.get(edge.from),
        b = positions.get(edge.to);
      if (!a || !b) return "";
      return `<path class="flow-edge" d="M${a.x + 180},${a.y + 32} C${a.x + 205},${a.y + 32} ${b.x - 25},${b.y + 32} ${b.x},${b.y + 32}" marker-end="url(#arrow)"><title>${e(edge.label)}</title></path>`;
    })
    .join("");
  const nodes = graph.nodes
    .map((n) => {
      const p = positions.get(n.id)!;
      const shortLabel =
        n.type === "value"
          ? money(n.value)
          : /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(n.label)
            ? `${n.type === "shipment" ? "Inbound" : "Order"} ${n.label.slice(0, 8)}`
            : n.label;
      const words = (shortLabel.match(/.{1,21}(?:\s|$)|.{1,21}/g) || []).map(
          (s) => s.trim(),
        ),
        lines: string[] = [];
      let line = "";
      for (const word of words) {
        if ((line + " " + word).trim().length > 21 && line) {
          lines.push(line);
          line = word;
        } else line = (line + " " + word).trim();
      }
      lines.push(line);
      return `<g class="flow-node ${n.type}"><title>${e(n.label)}: ${number(n.value)}</title><rect x="${p.x}" y="${p.y}" width="180" height="64" rx="6"/><text x="${p.x + 12}" y="${p.y + 22}">${lines
        .slice(0, 3)
        .map(
          (l, i) => `<tspan x="${p.x + 12}" dy="${i ? 16 : 0}">${e(l)}</tspan>`,
        )
        .join("")}</text></g>`;
    })
    .join("");
  return `<div class="graph-scroll" tabindex="0" role="region" aria-label="Blast radius flow, scroll horizontally"><svg class="graph" style="width:${width}px;min-width:${width}px" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="graph-title"><title id="graph-title">Decision impact: ${money(graph.valueAtRisk)} at risk</title><defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10z"/></marker></defs>${types.map((t, i) => `<text class="graph-heading" x="${i * 220 + 10}" y="19">${t === "value" ? "EXPOSURE" : t === "order" ? "DEMAND" : t.toUpperCase()}</text>`).join("")}${edges}${nodes}</svg></div><details><summary>Read the flow as text</summary><ul>${source.edges.map((edge) => `<li>${e(source.nodes.find((n) => n.id === edge.from)?.label)} to ${e(source.nodes.find((n) => n.id === edge.to)?.label)}: ${e(edge.label)}</li>`).join("")}</ul></details>`;
}

function cumulative(s: Simulation, dates: string[]) {
  let total = 0;
  return dates.map((date) => {
    const day = s.days.find((d) => d.date === date);
    total += day?.expectedBasketsPacked ?? day?.basketsPacked ?? 0;
    return Math.round(total);
  });
}

export function bindComparison(
  root: HTMLElement,
  without: Simulation,
  recommended: Simulation,
) {
  const slider = root.querySelector<HTMLInputElement>("#compare-date");
  if (!slider) return;
  const dates = [
    ...new Set([...without.days, ...recommended.days].map((d) => d.date)),
  ].sort();
  const a = cumulative(without, dates),
    b = cumulative(recommended, dates);
  const update = () => {
    const i = slider.valueAsNumber;
    const date = dateLabel(dates[i]);
    root.querySelector("#compare-label")!.textContent = date;
    slider.setAttribute("aria-valuetext", date);
    const change = b[i] - a[i];
    root.querySelector("#compare-output")!.textContent =
      `${number(b[i])} with vs ${number(a[i])} without (${change > 0 ? "+" : ""}${number(change)} baskets)`;
    const x = String(62 + (i * 658) / Math.max(1, dates.length - 1));
    for (const attr of ["x1", "x2"])
      root.querySelector("#compare-line")!.setAttribute(attr, x);
  };
  slider.addEventListener("input", update);
  update();
}

export function simulationMarkup(
  without: Simulation,
  withDecisions: Simulation,
): string {
  const dates = [
    ...new Set([...without.days, ...withDecisions.days].map((d) => d.date)),
  ].sort();
  if (!dates.length) return "<p>No simulation days are available.</p>";
  const a = cumulative(without, dates),
    b = cumulative(withDecisions, dates);
  const stepDays = Math.max(1, Math.ceil(dates.length / 8));
  const max = Math.max(1, ...a, ...b);
  const unit = 10 ** Math.floor(Math.log10(max / 4));
  const step = Math.max(
    1,
    ([1, 2, 5, 10].find((v) => v * unit >= max / 4) || 10) * unit,
  );
  const ceil = Math.ceil(max / step) * step;
  const ticks = Array.from(
    { length: Math.round(ceil / step) + 1 },
    (_, i) => i * step,
  );
  const x = (i: number) => 62 + (i * 658) / Math.max(1, dates.length - 1);
  const y = (v: number) => 190 - (v / ceil) * 156;
  const points = (values: number[]) =>
    values.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  return `<div class="section-heading"><div><p class="eyebrow">LOOK AHEAD</p><h2>Packing outlook</h2></div><span class="pill">Scenario estimate</span></div><p class="muted">Cumulative baskets packed, ${dateLabel(dates[0])} to ${dateLabel(dates.at(-1)!)}. Frozen starting inventory. Your recorded choices do not change this comparison.</p><div class="compare">
    <label for="compare-date">Through <strong id="compare-label"></strong></label>
    <input id="compare-date" type="range" min="0" max="${dates.length - 1}" value="${dates.length - 1}" step="1"/>
    <output id="compare-output" for="compare-date"></output>
  </div><div class="chart-legend"><span class="legend-with">With recommended decisions</span><span class="legend-without">Without decisions</span></div><div class="chart-scroll" tabindex="0" role="region" aria-label="Scenario comparison, scroll horizontally"><svg class="simulation" viewBox="0 0 750 230" role="img" aria-label="Cumulative baskets packed: ${number(b.at(-1)!)} with recommended decisions; ${number(a.at(-1)!)} without decisions.">${ticks
    .map((v) => {
      return `<line class="gridline" x1="62" x2="720" y1="${y(v)}" y2="${y(v)}"/><text x="50" y="${y(v) + 5}" text-anchor="end">${number(Math.round(v))}</text>`;
    })
    .join(
      "",
    )}<polyline class="line-without" points="${points(a)}"/><polyline class="line-with" points="${points(b)}"/>${dates.length === 1 ? `<circle cx="${x(0)}" cy="${y(a[0])}" r="4" fill="var(--chart-alt)"/><circle cx="${x(0)}" cy="${y(b[0])}" r="4" fill="var(--accent)"/>` : ""}${dates.map((d, i) => ((i % stepDays === 0 && dates.length - 1 - i >= stepDays * 0.7) || i === dates.length - 1 ? `<text x="${x(i)}" y="218" text-anchor="middle">${new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(new Date(d + "T00:00:00Z"))}</text>` : "")).join("")}<line id="compare-line" x1="720" x2="720" y1="25" y2="190" stroke="var(--muted)" stroke-dasharray="3 4"/></svg></div><details><summary>Daily scenario numbers</summary><div class="table-scroll" tabindex="0"><table><caption>Baskets packed each day, not cumulative</caption><thead><tr><th>Date</th><th>With decisions</th><th>Without</th></tr></thead><tbody>${dates.map((d) => `<tr><th>${e(d)}</th><td>${number(withDecisions.days.find((day) => day.date === d)?.basketsPacked || 0)}</td><td>${number(without.days.find((day) => day.date === d)?.basketsPacked || 0)}</td></tr>`).join("")}</tbody></table></div></details>`;
}
