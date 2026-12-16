/* Run with Playwright installed locally or RESTDOCS_PLAYWRIGHT pointing to it. */
const { chromium } = require(process.env.RESTDOCS_PLAYWRIGHT || "playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

(async () => {
  const base = process.env.BR_BASE_URL || "http://127.0.0.1:52773";
  const username = process.env.BR_SCO_USERNAME || "SuperUser";
  const password = process.env.BR_SCO_PASSWORD || "SYS";
  const browser = await chromium.launch({headless: true});
  try {
    const context = await browser.newContext({httpCredentials: {username, password}, viewport: {width: 1440, height: 1100}});
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    const errors = [];
    const external = [];
    page.on("pageerror", error => errors.push(error.message));
    await context.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin !== new URL(base).origin) {
        external.push(url.origin);
        return route.abort();
      }
      return route.continue();
    });
    const response = await page.goto(`${base}/api/docs/?app=/api/basketready`);
    assert.equal(response.status(), 200);
    await page.getByRole("status").filter({hasText: "operations from BasketReady.API.REST"}).waitFor();
    const operations = page.locator(".opblock");
    assert.ok(await operations.count() >= 3);
    async function authorize() {
      await page.getByRole("button", {name: "Authorize", exact: true}).click();
      await page.locator("#auth-basic-username").fill(username);
      await page.locator("#auth-basic-password").fill(password);
      await page.getByRole("button", {name: "Apply credentials", exact: true}).click();
      await page.getByRole("button", {name: "Close", exact: true}).click();
    }
    await authorize();
    const summary = page.locator(".opblock").filter({has: page.locator('.opblock-summary-path[data-path="/v1/summary"]')});
    await summary.locator(".opblock-summary").click();
    await summary.getByRole("button", {name: "Try it out"}).click();
    const called = page.waitForResponse(response => response.url() === `${base}/api/basketready/v1/summary`);
    await summary.getByRole("button", {name: "Execute", exact: true}).click();
    const result = await called;
    assert.equal(result.status(), 200);
    const dates = await result.json();
    assert.equal(dates.snapshotDate, "2026-12-11");
    assert.equal(dates.asOf, dates.planDate);
    assert.equal(dates.planDate, "2026-12-14");
    assert.ok((await result.request().allHeaders()).authorization?.startsWith("Basic "));
    await summary.locator(".responses-inner .response-col_status").filter({hasText: "200"}).first().waitFor();

    const lots = page.locator(".opblock").filter({has: page.locator('.opblock-summary-path[data-path="/v1/lots/next"]')});
    await lots.locator(".opblock-summary").click();
    await lots.getByRole("button", {name: "Try it out"}).click();
    await lots.locator('input[placeholder="item"]').fill("PART004");
    const lookup = page.waitForResponse(r => r.url() === base + "/api/basketready/v1/lots/next?item=PART004");
    await lots.getByRole("button", {name: "Execute", exact: true}).click();
    const responseLot = await lookup;
    assert.equal(responseLot.status(), 200);
    const stock = await responseLot.json();
    assert.equal(stock.item, "PART004");
    assert.ok(stock.lot.daysLeft > 21 && stock.lot.available > 0);
    assert.ok(stock.skipped.some(row => row.reason === "expired"));

    await page.getByLabel("Web application").selectOption("/api/restdocs-demo");
    await page.getByRole("status").filter({hasText: "3 operations from RESTDocs.Demo.REST"}).waitFor();
    await authorize();
    const item = page.locator(".opblock").filter({has: page.locator('.opblock-summary-path[data-path="/items/{id}"]')});
    await item.locator(".opblock-summary").click();
    await item.getByRole("button", {name: "Try it out"}).click();
    await item.locator('input[placeholder="id"]').fill("7");
    await item.locator('input[placeholder="asOf"]').fill("2026-12-11");
    const demoCall = page.waitForResponse(response => response.url().includes("/api/restdocs-demo/items/7?asOf=2026-12-11"));
    await item.getByRole("button", {name: "Execute", exact: true}).click();
    const demoResult = await demoCall;
    assert.equal(demoResult.status(), 200);
    assert.deepEqual(await demoResult.json(), {id: 7, asOf: "2026-12-11"});
    await item.locator(".responses-inner .response-col_status").filter({hasText: "200"}).first().waitFor();
    const destination = path.resolve(__dirname, "../docs/img/api-docs.png");
    fs.mkdirSync(path.dirname(destination), {recursive: true});
    // Request snippets can contain authorization headers; keep them out of artifacts.
    await page.screenshot({path: destination, fullPage: true, style: ".curl-command { display: none !important; }"});
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    console.log("RESTDocs browser passed: UI HTTP 200; Basic-authenticated BasketReady Summary and PART004 lookup 200; demo path/query try-it 200; no page errors; no external requests; screenshot docs/img/api-docs.png.");
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
