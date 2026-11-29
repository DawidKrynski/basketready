import { test, expect } from "@playwright/test";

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
  await page.screenshot({ path: "screenshots/desktop-plan.png" });
  const blockerButtons = page.locator("[data-blocker]");
  await expect(blockerButtons).toHaveCount(3);
  await blockerButtons.first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.locator(".graph")).toBeVisible();
  await expect(page.locator(".option")).toHaveCount(3);
  await page.screenshot({ path: "screenshots/desktop-decision.png" });
  const post1 = page.waitForResponse(
    (r) => r.url().includes("/decide") && r.request().method() === "POST",
  );
  await page.locator('[data-decide="A"]').click();
  expect((await post1).status()).toBe(409);
  await expect(page.locator("#decision-status")).toContainText(
    "Nothing was applied",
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
  await page.screenshot({
    path: "screenshots/pick-list-print.png",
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
  await page.screenshot({ path: "screenshots/phone-plan.png" });
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await page.locator("[data-blocker]").first().click();
  await expect(page.locator(".graph")).toBeVisible();
  await page.locator(".option").first().scrollIntoViewIfNeeded();
  await page.screenshot({ path: "screenshots/phone-decision-dark.png" });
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
  await page.screenshot({ path: "screenshots/phone-lot-dark.png" });
  await page.getByLabel("Component ID").fill("unknown");
  await page.getByRole("button", { name: "Find eligible lot" }).click();
  await expect(page.locator("#lot-result")).toContainText(
    "fixture covers PART004",
  );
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
    "No reserved lots to pick yet",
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
  await expect(page.locator('[data-decide="A"]')).toBeEnabled();
  await page.route('**/pack-plan', route => route.fulfill({ status: 503, json: { message: 'Inventory refresh unavailable' } }));
  await page.locator('[data-decide="A"]').click();
  await expect(page.locator('#decision-status')).toContainText('could not be reloaded');
  await expect(page.locator('[data-decide="A"]')).toBeDisabled();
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
