"use strict";
const get = id => document.getElementById(id);
const number = n => n.toLocaleString("en-US");
const usd = n => n.toLocaleString("en-US", { style: "currency", currency: "USD" });
const { before, after } = replay;
let plan = before;
let view = "baskets";
for (const [id, item] of Object.entries(before.items))
  get("item").add(new Option(id + " / " + item.name, id));
get("item").value = "PART004";
for (const zone of new Set([...before.picks, ...after.picks].map(row => row[0])))
  get("zone").add(new Option(zone, zone));

function display(next) {
  plan = next;
  const released = plan === after;
  get("hold").setAttribute("aria-pressed", String(!released));
  get("release").setAttribute("aria-pressed", String(released));
  get("affected").textContent = before.affected;
  get("humidity").textContent = plan.humidity + "%";
  get("cost").textContent = "Estimated handling cost if released: " + usd(before.cost) + ".";
  get("status").textContent = released ? "Released / recorded outcome" : "Held / starting plan";
  get("now").textContent = number(plan.basketsPackableNow);
  const later = plan.basketsPackableInHorizon - plan.basketsPackableNow;
  get("later").textContent = number(later) + " expected later";
  get("missing").textContent = number(plan.basketsDue - plan.basketsPackableInHorizon) + " short";
  document.querySelectorAll(".meter i").forEach((el, i) => {
    el.style.width = 100 * (i ? later : plan.basketsPackableNow) / plan.basketsDue + "%";
  });
  get("covered").textContent = number(plan.basketsPackableInHorizon) + " / " + number(plan.basketsDue);
  get("orders").textContent = plan.ordersPackable + " / " + plan.ordersDue;
  get("risk").textContent = usd(plan.valueAtRisk);
  detail();
}

function table(title, description, headers, rows, highlight) {
  get("heading").textContent = title;
  get("explain").textContent = description;
  function row(values, tag) {
    const tr = document.createElement("tr");
    for (const value of values) {
      const cell = document.createElement(tag);
      cell.textContent = value;
      tr.append(cell);
    }
    if (highlight && values[0] === highlight) tr.className = "next";
    return tr;
  }
  document.querySelector("thead").replaceChildren(row(headers, "th"));
  document.querySelector("tbody").replaceChildren(...rows.map(data => row(data, "td")));
}

function detail() {
  get("item-label").hidden = view !== "lots";
  get("zone-label").hidden = view !== "picks";
  if (view === "baskets") {
    table("Packing capacity", "Change the inspection outcome to compare available stock with projected receipts. Each product is rounded separately.",
      ["Gift basket", "Today", "By Dec 21", "Due"], plan.baskets.map(b => [b.name, b.packableNow, b.packableInHorizon, b.basketsDue]));
  } else if (view === "lots") {
    const item = plan.items[get("item").value];
    const verdict = item.next ? "Pick lot " + item.next + " first." : "No eligible lot.";
    table("Next eligible lot", verdict + " Stock must have more than 21 days left. Available units exclude reservations. Lot IDs are shortened.",
      ["Lot", "Expires", "Available", "Eligibility"], item.lots, item.next);
  } else if (view === "picks") {
    const zone = get("zone").value;
    const rows = plan.picks.filter(row => !zone || row[0] === zone);
    table("Today's pick list", number(plan.lines) + " physical order lines grouped by zone, component and lot. IDs are shortened.",
      ["Component", "Zone", "Lot", "Units"], rows.map(([area, id, lot, qty]) => [plan.items[id].name, area, lot, number(qty)]));
  } else {
    table("Supplier reliability", "Delivered shipment lines ranked by on-time share. Start with the lowest rate when confirming the next delivery.",
      ["Supplier", "On time", "Delivered", "Rate"], plan.suppliers.map(([name, count, total]) => [name, count, total, (100 * count / total).toFixed(2) + "%"]));
  }
}
get("hold").onclick = () => display(before);
get("release").onclick = () => display(after);
get("item").onchange = get("zone").onchange = detail;
for (const button of document.querySelectorAll("nav button")) {
  button.onclick = () => {
    view = button.dataset.view;
    for (const tab of document.querySelectorAll("nav button"))
      tab.setAttribute("aria-pressed", String(tab === button));
    detail();
  };
}
display(before);
