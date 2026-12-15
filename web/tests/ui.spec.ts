import { test as base, expect } from "@playwright/test";

// An existing isolated Chromium may be supplied instead of launching one per worker.
const test = process.env.BR_CDP ? base.extend({
  browser: [async ({ playwright }, use) => {
    const browser = await playwright.chromium.connectOverCDP(process.env.BR_CDP!);
    await use(browser);
    await browser.close();
  }, { scope: "worker" }],
}) : base;

test("desktop plan, stale decision, refreshed numbers, graph and print list", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.locator(".basket-card")).toHaveCount(8);
  await expect(page.locator(".brief-line")).toContainText("3,810");
  await expect(page.locator(".brief-line")).toContainText("5,200");
  await expect(page.locator(".brief-line")).toContainText("$31,250.50");
  await expect(page.locator(".simulation")).toBeVisible();
  await page.screenshot({ animations: "disabled", path: "screenshots/fixtures/desktop-plan.png" });
  const blockerButtons = page.locator("[data-blocker]");
  await expect(blockerButtons).toHaveCount(3);
  await blockerButtons.first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.locator(".graph")).toBeVisible();
  await expect(page.locator(".option")).toHaveCount(3);
  await page.screenshot({ animations: "disabled", path: "screenshots/fixtures/desktop-decision.png" });
  const post1 = page.waitForResponse(
    (r) => r.url().includes("/decide") && r.request().method() === "POST",
  );
  await page.locator('[data-decide="A"]').click();
  expect((await post1).status()).toBe(409);
  await expect(page.locator("#decision-status")).toContainText(
    "We reloaded",
  );
  await expect(page.locator(".brief-line")).toContainText("3,810");
  const post2 = page.waitForResponse(
    (r) => r.url().includes("/decide") && r.request().method() === "POST",
  );
  await page.locator('[data-decide="A"]').click();
  const response = await post2;
  expect(response.request().postDataJSON()).toEqual({
    option: "A",
    planVersion: "fixture-v2",
  });
  expect(response.status()).toBe(200);
  await expect(page.locator("#decision-status")).toContainText(
    "Decision A recorded",
  );
  await expect(page.locator(".brief-line")).toContainText("4,130");
  await expect(page.locator(".brief-line")).toContainText("$16,550.50");
  await expect(page.locator('[data-decide="A"]')).toHaveText("Resolved");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await expect(blockerButtons).toHaveCount(2);
  await page
    .getByRole("button", { name: "Today's pick list", exact: true })
    .click();
  await expect(page.locator(".zone")).toHaveCount(2);
  await expect(page.locator(".pick-list")).toContainText("fixture-v3");
  await expect(page.locator(".pick-list")).toContainText("SO-REVIEW-PROD001");
  await page.emulateMedia({ media: "print" });
  await expect(page.locator(".masthead")).not.toBeVisible();
  await expect(page.locator(".pick-list")).toBeVisible();
  await page.screenshot({ animations: "disabled",
    path: "screenshots/fixtures/pick-list-print.png",
    fullPage: true,
  });
  await page.emulateMedia({ media: "screen" });
  expect(errors).toEqual([]);
});

test("phone layout, theme, lot lookup and keyboard focus", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.locator(".basket-card")).toHaveCount(8);
  await expect(page.locator(".simulation")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({ animations: "disabled", path: "screenshots/fixtures/phone-plan.png" });
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await page.locator("[data-blocker]").first().click();
  await expect(page.locator(".graph")).toBeVisible();
  await page.locator(".option").first().scrollIntoViewIfNeeded();
  await page.screenshot({ animations: "disabled", path: "screenshots/fixtures/phone-decision-dark.png" });
  await page.keyboard.press("Tab");
  expect(
    await page.evaluate(() =>
      document.querySelector("dialog")!.contains(document.activeElement),
    ),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(page.locator("[data-blocker]").first()).toBeFocused();
  await page.getByRole("button", { name: "Lot lookup", exact: true }).click();
  await page.getByRole("button", { name: "Find eligible lot" }).click();
  await expect(page.locator("#lot-result")).toContainText("Pick GB-1208");
  await expect(page.locator("#lot-result")).toContainText(
    "expires within 21 days",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.locator("#lot-result").scrollIntoViewIfNeeded();
  await page.screenshot({ animations: "disabled", path: "screenshots/fixtures/phone-lot-dark.png" });
  await page.getByLabel("Component ID").fill("unknown");
  await page.getByRole("button", { name: "Find eligible lot" }).click();
  await expect(page.locator("#lot-result")).toContainText(
    "fixture covers PART004",
  );
  await page.getByRole('button', { name: "Today's pick list", exact: true }).click();
  await expect(page.locator('thead').first()).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  expect(await page.locator('thead th').first().evaluate(el => getComputedStyle(el).backgroundColor)).toBe('rgb(255, 255, 255)');
  await page.emulateMedia({ media: 'screen' });
});

test("live-style missing endpoints and independent graph failure remain usable", async ({
  page,
}) => {
  await page.route("**/pack-plan", (route) =>
    route.fulfill({
      status: 503,
      json: { error: "unavailable", message: "Plan is being installed" },
    }),
  );
  await page.goto("/");
  await expect(page.locator("#notice")).toContainText(
    "Plan is being installed",
  );
  await expect(page.locator("#clock")).toContainText("Dec 11, 2026");
  await page.getByRole("button", { name: "Lot lookup", exact: true }).click();
  await page.getByRole("button", { name: "Find eligible lot" }).click();
  await expect(page.locator("#lot-result")).toContainText("Pick GB-1208");
  await page.unroute("**/pack-plan");
  await page.getByRole("button", { name: "Pack plan", exact: true }).click();
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.locator(".basket-card")).toHaveCount(8);
  await page.route("**/graph?*", (route) =>
    route.fulfill({ status: 503, json: { message: "Graph unavailable" } }),
  );
  await page.locator("[data-blocker]").first().click();
  await expect(page.locator("#graph-area")).toContainText("Graph unavailable");
  await expect(page.locator('[data-decide="A"]')).toBeEnabled();
});

test("empty plan, escaped server text and invalid decision options", async ({
  page,
  request,
}) => {
  const response = await request.get("/api/basketready/v1/pack-plan");
  const plan = await response.json();
  plan.blockers = [];
  plan.baskets[0].name = "<img src=x onerror=alert(1)>";
  await page.route("**/pack-plan", (route) => route.fulfill({ json: plan }));
  await page.route("**/pick-list?*", (route) =>
    route.fulfill({ json: { lines: [], planVersion: plan.planVersion } }),
  );
  await page.goto("/");
  await expect(page.locator(".blockers")).toContainText("No open blockers");
  await expect(page.locator(".basket-card").first()).toContainText(
    "<img src=x onerror=alert(1)>",
  );
  expect(await page.locator(".basket-card img").count()).toBe(0);
  await page
    .getByRole("button", { name: "Today's pick list", exact: true })
    .click();
  await expect(page.locator(".pick-list")).toContainText(
    "No eligible picks for today",
  );
  await expect(
    page.getByRole("button", { name: "Print pick list" }),
  ).toBeDisabled();
  const invalid = await request.post(
    "/api/basketready/v1/blockers/BR-BLK-PART004-20261211/decide",
    { data: { option: "Z", planVersion: plan.planVersion } },
  );
  expect(invalid.status()).toBe(400);
});

test('uncertain writes and failed stale refresh cannot be submitted twice', async ({ page }) => {
  await page.goto('/');
  await page.locator('[data-blocker]').first().click();
  await expect(page.locator('[data-decide="A"]')).toBeEnabled();
  let posts = 0;
  await page.route('**/decide?*', async route => {
    posts += 1;
    await route.fulfill({ status: 500, json: { message: 'Decision status unavailable' } });
  });
  await page.locator('[data-decide="A"]').click();
  await expect(page.locator('#decision-status')).toContainText('Could not confirm');
  await expect(page.locator('[data-decide="A"]')).toBeDisabled();
  expect(posts).toBe(1);
  await page.getByRole('button', { name: 'Close blocker panel' }).click();
  await page.unroute('**/decide?*');
  await page.locator('[data-blocker]').first().click();
  await expect(page.locator('[data-decide="A"]')).toBeDisabled();
  await expect(page.locator('#decision-status')).toContainText('refresh the plan');
  expect(posts).toBe(1);
  await page.getByRole('button', { name: 'Close blocker panel' }).click();
  await page.getByRole('button', { name: 'Refresh', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Refresh', exact: true })).toBeEnabled();
  await page.locator('[data-blocker]').first().click();
  await expect(page.locator('[data-decide="A"]')).toBeEnabled();
  await page.route('**/pack-plan', route => route.fulfill({ status: 503, json: { message: 'Inventory refresh unavailable' } }));
  await page.locator('[data-decide="A"]').click();
  await expect(page.locator('#decision-status')).toContainText('could not be reloaded');
  await expect(page.locator('[data-decide="A"]')).toBeDisabled();
});

test('a failed manual refresh keeps the old plan read-only until recovery', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.basket-card')).toHaveCount(8);
  await page.route('**/pack-plan', route => route.fulfill({ status: 503, json: { message: 'Inventory refresh unavailable' } }));
  await page.getByRole('button', { name: 'Refresh', exact: true }).click();
  await expect(page.locator('#notice')).toContainText('last loaded version');
  await page.locator('[data-blocker]').first().click();
  await expect(page.locator('[data-decide="A"]')).toBeDisabled();
  await expect(page.locator('#decision-status')).toContainText('refresh the plan');
  await page.getByRole('button', { name: 'Close blocker panel' }).click();
  await page.unroute('**/pack-plan');
  await page.getByRole('button', { name: 'Refresh', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Refresh', exact: true })).toBeEnabled();
  await page.locator('[data-blocker]').first().click();
  await expect(page.locator('[data-decide="A"]')).toBeEnabled();
});

test('fixture replay is idempotent and pick quantities follow the new plan', async ({ request }) => {
  const before = await (await request.get('/api/basketready/v1/pack-plan')).json();
  expect(before.baskets.reduce((sum: number, b: { packableNow: number }) => sum + b.packableNow, 0)).toBe(before.totals.basketsPackableNow);
  expect(before.baskets.reduce((sum: number, b: { basketsDue: number }) => sum + b.basketsDue, 0)).toBe(before.totals.basketsDue);
  const endpoint = '/api/basketready/v1/blockers/BR-BLK-PART004-20261211/decide';
  const stale = await request.post(endpoint, { data: { option: 'A', planVersion: before.planVersion } });
  expect(stale.status()).toBe(409);
  const current = await (await request.get('/api/basketready/v1/pack-plan')).json();
  const first = await request.post(endpoint, { data: { option: 'A', planVersion: current.planVersion } });
  const result = await first.json();
  expect(result.replayed).toBe(false);
  const after = await (await request.get('/api/basketready/v1/pack-plan')).json();
  const replay = await request.post(endpoint, { data: { option: 'A', planVersion: current.planVersion } });
  expect((await replay.json()).replayed).toBe(true);
  expect(await (await request.get('/api/basketready/v1/pack-plan')).json()).toEqual(after);
  const lateStale = await request.post(endpoint, { data: { option: 'B', planVersion: before.planVersion } });
  expect(lateStale.status()).toBe(409);
  expect((await lateStale.json()).currentPlanVersion).toBe(after.planVersion);
  expect(await (await request.get('/api/basketready/v1/pack-plan')).json()).toEqual(after);
  const pick = await (await request.get('/api/basketready/v1/pick-list')).json();
  expect(pick.planVersion).toBe(after.planVersion);
  for (const line of pick.lines) {
    const basket = after.baskets.find((b: { productId: string }) => b.productId === line.basketProductId);
    const component = basket.components.find((c: { componentId: string }) => c.componentId === line.componentId);
    expect(line.qty).toBe(basket.packableNow * component.qtyPerBasket);
  }
});

test('light and dark semantic text colors meet normal-text contrast', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.basket-card')).toHaveCount(8);
  for (const theme of ['light', 'dark']) {
    await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
    const ratios = await page.evaluate(() => {
      const style = getComputedStyle(document.documentElement);
      const color = (name: string) => style.getPropertyValue(name).trim();
      const luminance = (hex: string) => {
        const digits = hex.slice(1).length === 3 ? hex.slice(1).split('').map(c => c + c).join('') : hex.slice(1);
        const rgb = [0, 2, 4].map(i => parseInt(digits.slice(i, i + 2), 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
        return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
      };
      return [['--ink', '--surface'], ['--muted', '--surface'], ['--muted', '--bg'], ['--accent', '--surface'], ['--accent', '--accent-soft'], ['--risk', '--risk-soft']].map(([fg, bg]) => {
        const a = luminance(color(fg)), b = luminance(color(bg));
        return { pair: `${fg}/${bg}`, ratio: (Math.max(a, b) + .05) / (Math.min(a, b) + .05) };
      });
    });
    for (const { pair, ratio } of ratios) expect(ratio, `${theme}: ${pair}`).toBeGreaterThanOrEqual(4.5);
  }
});

test('Monday headline and four decision types use the unified routes', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/?scenario=monday');
  await expect(page.locator('#clock')).toContainText('Monday, Dec 14 - data as of Friday, Dec 11 close');
  await expect(page.locator('.headline > div')).toHaveCount(3);
  await expect(page.locator('.headline')).toContainText('$134,890.75');
  await expect(page.locator('[data-blocker]')).toHaveCount(4);
  await page.screenshot({ animations: "disabled", path: 'screenshots/fixtures/monday-headline.png' });
  for (const [kind, label] of [
    ['shortage', 'Not enough to pack'], ['waste', 'Will expire before it ships'],
    ['buying', 'Order arrives when we cannot use it'], ['humidity', 'Humidity alert'],
  ]) {
    await page.locator(`[data-blocker="REVIEW-${kind}"]`).click();
    await expect(page.locator('#blocker-content > .decision-kind')).toHaveText(label);
    await expect(page.locator('.graph')).toBeVisible();
    await page.screenshot({ animations: "disabled", path: `screenshots/fixtures/${kind}-decision.png` });
    await page.keyboard.press('Escape');
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Switch to dark theme' }).click();
  await page.screenshot({ animations: "disabled", path: 'screenshots/fixtures/monday-phone-dark.png' });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.locator('[data-blocker="REVIEW-waste"]').click();
  const first = page.waitForResponse(r => r.url().includes('/decisions/REVIEW-waste/decide'));
  await page.locator('[data-decide="A"]').click();
  expect((await first).status()).toBe(409);
  await expect(page.locator('#decision-status')).toContainText('We reloaded');
  const second = page.waitForResponse(r => r.url().includes('/decisions/REVIEW-waste/decide'));
  await page.locator('[data-decide="A"]').click();
  expect((await second).status()).toBe(200);
  await expect(page.locator('#decision-status')).toContainText('recorded');
});

test('empty unified list wins over legacy blockers and missing headline values stay unknown', async ({ page, request }) => {
  const plan = await (await request.get('/api/basketready/v1/pack-plan')).json();
  plan.decisions = [];
  plan.headline = { packReadyToday: 0, wasteValue: 0.01, valueAtRisk: null };
  plan.baskets = [];
  await page.route('**/pack-plan', r => r.fulfill({ json: plan }));
  await page.goto('/');
  await expect(page.locator('[data-blocker]')).toHaveCount(0);
  await expect(page.locator('.blockers')).toContainText('No open blockers');
  await expect(page.locator('.headline')).toContainText('$0.01');
  await expect(page.locator('.headline')).toContainText('Not available');
  await expect(page.locator('.basket-grid')).toContainText('No baskets due in this horizon');
  await expect(page.locator('body')).not.toContainText('NaN');
});

for (const orderCount of [1, 30]) {
  test(`readable impact graph for ${orderCount} orders, long labels and large numbers`, async ({ page, request }) => {
    const plan = await (await request.get('/api/basketready/v1/pack-plan')).json();
    plan.baskets[0].name = 'A very long seasonal basket name with individually wrapped gingerbread and chocolate cookies';
    plan.baskets[0].packableNow = 12345678.987654;
    plan.blockers = Array.from({ length: 30 }, (_, i) => ({ ...plan.blockers[0], issueUid: i ? `review-${i}` : plan.blockers[0].issueUid }));
    const orders = Array.from({ length: orderCount }, (_, i) => ({ id: `o-${i}`, type: 'order', label: `LongOrderIdentifierWithoutSpaces${i}AndMoreText`, value: 1 }));
    const graph = { valueAtRisk: 99999999.99,
      nodes: [{ id: 'basket', type: 'basket', label: 'Chocolate gift basket', value: orderCount }, ...orders],
      edges: orders.map(o => ({ from: 'basket', to: o.id, label: 'Required for shipment' })) };
    await page.route('**/pack-plan', r => r.fulfill({ json: plan }));
    await page.route('**/graph?*', r => r.fulfill({ json: graph }));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');
    await expect(page.locator('[data-blocker]')).toHaveCount(30);
    await expect(page.locator('.basket-card').first()).toContainText('12,345,678.99');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.locator('[data-blocker]').first().click();
    await expect(page.locator('.graph')).toBeVisible();
    expect(await page.locator('.flow-node.order').count()).toBe(Math.min(orderCount, 4));
    await page.getByText('Read the flow as text', { exact: true }).click();
    await expect(page.locator('#graph-area li')).toHaveCount(orderCount);
    await page.locator('[data-decide="A"]').scrollIntoViewIfNeeded();
    await expect(page.locator('[data-decide="A"]')).toBeVisible();
  });
}

test('unified detail falls back only on 404 while writes keep the new endpoint', async ({ page }) => {
  await page.route('**/decisions/REVIEW-buying?*', r => r.fulfill({ status: 404, json: { error: 'not-found' } }));
  await page.goto('/?scenario=monday');
  await page.locator('[data-blocker="REVIEW-buying"]').click();
  await expect(page.locator('[data-decide="A"]')).toBeEnabled();
  const response = page.waitForResponse(r => r.url().includes('/decisions/REVIEW-buying/decide'));
  await page.locator('[data-decide="A"]').click();
  expect((await response).status()).toBe(409);
});

test("later decisions stay ranked, filterable and stable on a scrolled queue", async ({ page, request }) => {
  const plan = await (await request.get("/api/basketready/v1/pack-plan")).json();
  const first = plan.blockers[0];
  const rows = Array.from({length: 17}, (_, i) => ({
    ...first, rank: i+1, netValue: 2000-i, valueAtRisk: i*500,
    issueUid: i === 16 ? first.issueUid : "ROW-" + i, type: i === 16 ? "shortage" : "buying",
  }));
  plan.decisionCounts = {total: rows.length};
  plan.decisions = rows.slice(0,10);
  await page.route("**/pack-plan", route => route.fulfill({json:plan}));
  await page.route("**/decisions?*", route => {
    expect(new URL(route.request().url()).searchParams.get("offset")).toBe("10");
    return route.fulfill({json:{total: rows.length, decisions:rows.slice(10), planVersion:plan.planVersion}});
  });
  await page.goto("/");
  const buttons = page.locator("[data-blocker]");
  await expect(buttons).toHaveCount(17);
  await expect(buttons.first()).toContainText("#1 · Buying");
  await buttons.last().scrollIntoViewIfNeeded();
  const position = () => page.locator("#queue").evaluate(el=>[el.scrollTop,window.scrollY]);
  const before = await position();
  expect(before[0]).toBeGreaterThan(80);
  await buttons.last().click();
  await expect(page.locator(".option").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(buttons.last()).toBeFocused();
  expect(await position()).toEqual(before);
  await page.selectOption("#decision-filter","shortage");
  await expect(buttons).toHaveCount(1);
  await expect(buttons.first()).toContainText("#17 · Shortage");
});

test("inconsistent decision pages cannot be combined or used to write", async ({ page, request }) => {
  const plan = await (await request.get("/api/basketready/v1/pack-plan")).json();
  plan.decisions = [plan.blockers[0]];
  plan.decisionCounts = {total: 2};
  await page.route("**/pack-plan", route => route.fulfill({json:plan}));
  await page.route("**/decisions?*", route => route.fulfill({json:{total:2, decisions:[plan.blockers[1]], planVersion:"changed"}}));
  await page.goto("/");
  await expect(page.locator("#queue-status")).toContainText("queue changed");
  await expect(page.locator("[data-blocker]")).toHaveCount(1);
  await page.locator("[data-blocker]").click();
  await expect(page.locator("[data-decide]").first()).toBeDisabled();
});

test("recipe to lot lookup, pick filters, temporary marks and scroll stability", async ({ page }) => {
  await page.setViewportSize({width:390,height:844});
  await page.goto("/");
  await page.locator(".basket-card summary").first().click();
  await page.locator('[data-lot="PART004"]').first().click();
  await expect(page.locator("#lot-result")).toContainText("Pick GB-1208");
  await page.locator('[data-view="pick"]').click();
  const search = page.locator("#pick-search");
  await search.fill("PART001");
  await expect(page.locator(".zone:visible")).toHaveCount(1);
  const mark = page.locator(".zone:visible input:visible").last();
  await mark.scrollIntoViewIfNeeded();
  const top = await page.evaluate(()=>window.scrollY);
  expect(top).toBeGreaterThan(80);
  await mark.check();
  expect(await page.evaluate(()=>window.scrollY)).toBe(top);
  await expect(page.locator("#pick-count")).toContainText("1 of");
  await search.fill("no matches");
  await expect(page.locator("#print")).toBeDisabled();
  await search.clear();
  await expect(page.locator("#print")).toBeEnabled();
  await expect(page.locator(".zone input:checked")).toHaveCount(1);
  await page.selectOption("#pick-zone","1");
  await expect(page.locator(".zone:visible")).toHaveCount(1);
});

test("comparison accumulates fractional forecasts before rounding and responds to the selected date", async ({page})=>{
  await page.route("**/simulate?*", route => {
    const policy = new URL(route.request().url()).searchParams.get("policy");
    const days = [11,12,13].map(day => ({date: "2026-12-"+day,basketsPacked:0,expectedBasketsPacked:policy==="none"?0:.45}));
    return route.fulfill({json:{days,policy}});
  });
  await page.goto("/");
  await expect(page.locator("#compare-output")).toContainText("1 with vs 0 without");
  await page.locator("#compare-date").press("Home");
  await expect(page.locator("#compare-output")).toContainText("0 with vs 0 without");
  await expect(page.locator("#compare-label")).toContainText("Dec 11");
});
