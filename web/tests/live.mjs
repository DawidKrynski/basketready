import { chromium, expect } from "@playwright/test";
import assert from "node:assert/strict";
const base = process.env.BR_BASE_URL || "http://127.0.0.1:52773";
const browser = process.env.BR_CDP ? await chromium.connectOverCDP(process.env.BR_CDP) : await chromium.launch(process.env.BR_CHROMIUM ? { executablePath: process.env.BR_CHROMIUM } : {});
const context = await browser.newContext({ baseURL: base, viewport: { width: 1440, height: 900 }, locale: "en-US", colorScheme: "light" });
const page = await context.newPage();
const errors = [];
page.on("pageerror", e => errors.push(e.message));
const captureOnly = process.env.BR_CAPTURE_ONLY === "1";
const api = "/csp/pack/api/v1";
const overflow = async () => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
try {
  // No Basic headers, httpCredentials, storage state or pre-existing cookies.
  await page.goto(base + "/basketready/index.html");
  await expect(page.locator("[name=IRISUsername]")).toBeVisible();
  assert.equal((await context.request.get(api + "/pack-plan")).status(), 401);
  await page.locator("[name=IRISUsername]").fill(process.env.BR_SCO_USERNAME || "SuperUser");
  await page.locator("[name=IRISPassword]").fill(process.env.BR_SCO_PASSWORD || "SYS");
  await page.locator("[name=IRISLogin]").click();
  await expect(page.getByRole("heading", { name: "Monday Pack Plan", exact: true })).toBeVisible();
  await expect(page.locator(".basket-card")).toHaveCount(8);
  await expect(page.locator(".simulation")).toBeVisible();
  const before = await (await context.request.get(api + "/pack-plan")).json();
  assert.ok(before.planVersion);
  await expect(page.locator("[data-blocker]")).toHaveCount(before.decisionCounts.total);
  await expect(page.locator("#indicators")).toContainText("humidity");
  const scenario = await (await context.request.get(api + "/simulate?policy=recommended")).json();
  await expect(page.locator("#compare-output")).toContainText(scenario.totals.basketsPacked.toLocaleString("en-US") + " with");
  if (before.decisionCounts.shortage) {
    await page.selectOption("#decision-filter", "shortage");
    await expect(page.locator("[data-blocker]")).toHaveCount(before.decisionCounts.shortage);
    await page.selectOption("#decision-filter", "");
  }
  await overflow();
  await page.screenshot({ animations: "disabled", path: "screenshots/desktop-plan.png" });
  console.log(`Fresh browser login: cookie-only plan ${before.planVersion}; ${before.totals.basketsPackableNow} ready, ${before.totals.basketsDue} due, $${before.totals.valueAtRisk} at risk`);
  await page.locator('#simulation').scrollIntoViewIfNeeded();
  await page.screenshot({ animations: "disabled", path: "screenshots/desktop-outlook.png" });
  await page.evaluate(() => window.scrollTo(0, 0));
  let route = "/blockers/unknown/decide";
  if (!captureOnly) {
    const entries = before.decisions ?? before.blockers;
    const chosen = entries.find(b => b.type === "humidity" && b.alertDate === before.planDate && b.status === "workflow")
      ?? entries.find(b => b.status === "workflow" && b.options.some(o=>o.recommended && o.savedBaskets > 0));
    if (!chosen) throw new Error("Live decision acceptance requires an open decision; this demo has already been resolved.");
    await page.locator("#opportunity button").click();
    await expect(page.locator("#blocker-content")).toContainText(chosen.issueUid);
    await expect(page.locator(".option").first()).toBeVisible();
    await expect(page.locator(".graph")).toBeVisible();
    await page.screenshot({path:"screenshots/desktop-decision.png"});
    await page.keyboard.press("Escape");
    await page.setViewportSize({ width: 390, height: 844 });
    await overflow();
    await page.screenshot({ animations: "disabled", path: "screenshots/phone-plan.png" });
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await page.locator(`[data-blocker="${chosen.issueUid}"]`).click();
    await expect(page.locator(".graph")).toBeVisible();
    await page.locator(".option").first().scrollIntoViewIfNeeded();
    const option = chosen.options.find(o => o.recommended) || chosen.options[0];
    route = (before.decisions ? "/decisions/" : "/blockers/") + encodeURIComponent(chosen.issueUid) + "/decide";
    // Browser cookie alone cannot be used by a cross-origin HTML form to write.
    const rejected = await context.request.post(api + route, { data: { option: option.option, planVersion: before.planVersion } });
    assert.equal(rejected.status(), 403);
    const pending = page.waitForResponse(r => r.request().method() === "POST" && r.url().includes("/decide"));
    await page.locator(`[data-decide="${option.option}"]`).click();
    const response = await pending;
    assert.equal(response.status(), 200, await response.text());
    assert.equal(response.request().headers().authorization, undefined);
    const result = await response.json();
    assert.equal(result.status, "closed");
    await expect(page.locator("#decision-status")).toContainText("recorded");
    await expect(page.locator("#blocker-title")).toHaveText("Decision completed", {timeout: 30000});
    await expect(page.locator("#blocker-content")).toContainText("Updated plan estimates");
    const after = await (await context.request.get(api + "/pack-plan")).json();
    assert.notEqual(after.planVersion, before.planVersion);
    assert.ok(after.totals.valueAtRisk < before.totals.valueAtRisk);
    console.log(`Live decision: ${result.issueUid}, option ${result.option}, ${result.reservations} reservations, ${result.pickListLines} picks; risk $${before.totals.valueAtRisk} -> $${after.totals.valueAtRisk}`);
    await page.keyboard.press("Escape");
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ animations: "disabled", path: "screenshots/phone-plan.png" });
  if (await page.getByRole('button', { name: 'Switch to dark theme' }).count())
    await page.getByRole('button', { name: 'Switch to dark theme' }).click();
  await page.getByRole("button", { name: "Lot lookup", exact: true }).click();
  await page.getByRole("button", { name: "Find eligible lot" }).click();
  await expect(page.locator(".lot-answer h3")).toBeVisible();
  await overflow();
  await page.locator("#lot-result").scrollIntoViewIfNeeded();
  await page.screenshot({ animations: "disabled", path: "screenshots/phone-lot-dark.png" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "Today's pick list", exact: true }).click();
  await expect(page.locator(".zone").first()).toBeVisible();
  await page.locator(".pick-list").evaluate(el=>el.scrollIntoView());
  await page.screenshot({ animations: "disabled", path: "screenshots/desktop-pick-list.png" });
  await page.emulateMedia({ media: "print" });
  await expect(page.locator(".masthead")).not.toBeVisible();
  await page.screenshot({ animations: "disabled", path: "screenshots/pick-list-print.png" });
  await page.emulateMedia({ media: "screen" });
  await page.getByRole("link", { name: "Sign out", exact: true }).click();
  await expect(page.locator("[name=IRISUsername]")).toBeVisible();
  assert.equal((await context.request.get(api + "/pack-plan")).status(), 401);
  assert.equal((await context.request.post(api + route, { headers: { "X-BasketReady-Request": "1" }, data: { option: "A", planVersion: before.planVersion } })).status(), 401);
  await page.goBack();
  await page.reload();
  await expect(page.locator("[name=IRISUsername]")).toBeVisible();
  assert.deepEqual(errors, []);
  console.log(`PASS: login -> live plan -> ${captureOnly ? "capture only (no decision submitted)" : "native decision"} -> pick list -> logout; unauthorized reads/writes rejected; 6 live screenshots; no script errors`);
} finally { await context.close(); await browser.close(); }
