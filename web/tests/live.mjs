import { chromium, request } from "@playwright/test";
import assert from "node:assert/strict";
const base = process.env.BR_BASE_URL || "http://127.0.0.1:52783";
const username = process.env.BR_SCO_USERNAME || "SuperUser";
const password = process.env.BR_SCO_PASSWORD || "SYS";
const auth = {
  Authorization:
    "Basic " + Buffer.from(`${username}:${password}`).toString("base64"),
};
const client = await request.newContext({
  baseURL: base,
  extraHTTPHeaders: auth,
});
const anonymous = await request.newContext({ baseURL: base });
const path = "/basketready/index.html";
const html = await client.get(path);
assert.equal(html.status(), 200, "Authenticated UI");
const content = await html.text();
assert.ok(
  content.includes("Monday Pack Plan"),
  "Static index must be the app, not a login/error page",
);
const assets = [
  ...content.matchAll(/(?:src|href)="(\.\/assets\/[^\"]+)"/g),
].map((m) => m[1]);
assert.equal(assets.length, 2);
for (const url of [path, ...assets.map((a) => "/basketready/" + a.slice(2))]) {
  const response = await client.get(url);
  assert.equal(response.status(), 200, url);
  const unauthenticated = await anonymous.get(url);
  assert.ok(
    [401, 403, 404].includes(unauthenticated.status()) ||
      !(await unauthenticated.text()).includes(
        url.endsWith("html")
          ? "Monday Pack Plan"
          : (await response.text()).slice(0, 80),
      ),
    "Anonymous access must not expose bundle",
  );
  console.log(
    `${url.split("/").at(-1)}: authenticated ${response.status()}, anonymous ${unauthenticated.status()}`,
  );
}
const summary = await client.get("/api/basketready/v1/summary");
assert.equal(summary.status(), 200);
const data = await summary.json();
assert.equal(data.asOf, "2026-12-11");
assert.equal(Object.keys(data.kpis).length, 6);
console.log(
  `Live summary: ${summary.status()}, business date ${data.asOf}, ${Object.keys(data.kpis).length} KPIs`,
);
const browser = await chromium.launch(
  process.env.BR_CHROMIUM ? { executablePath: process.env.BR_CHROMIUM } : {},
);
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    extraHTTPHeaders: auth,
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(base + path);
  await page
    .getByRole("heading", { name: "Monday Pack Plan", exact: true })
    .waitFor();
  await page.getByRole("button", { name: "Lot lookup", exact: true }).click();
  await page.getByRole("button", { name: "Find eligible lot" }).click();
  await page.locator(".lot-answer h3").waitFor();
  assert.ok(
    (await page.locator(".lot-answer").innerText()).includes("93"),
    "Live PART004 availability",
  );
  assert.ok(
    (await page.locator(".lot-answer").innerText()).includes("2027-01-04"),
    "Live FEFO expiry",
  );
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    true,
  );
  assert.deepEqual(errors, []);
  console.log(
    "IRIS browser: real bundle loaded, live PART004 lot selected, no script errors",
  );
  for (const url of [
    "/csp/basketready/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=BasketReady/Warehouse.dashboard",
    "/csp/sys/exp/%25CSP.UI.Portal.SQL.Home.zen?$NAMESPACE=SC",
    "/csp/sc/EnsPortal.MessageViewer.zen?$NAMESPACE=SC",
  ]) {
    const response = await client.get(url);
    console.log(`Native link ${url.split("?")[0]}: HTTP ${response.status()}`);
  }
} finally {
  await browser.close();
  await client.dispose();
  await anonymous.dispose();
}
