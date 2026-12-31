import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("#duration")).toHaveText("30:00");
  await expect(page.locator("#speed")).toBeVisible();
});
test("drag the route, change speed, seek and reset", async ({ page }) => {
  const start = page.locator("#start");
  const pos = await start.boundingBox();
  await page.mouse.move(pos.x + 23, pos.y + 23);
  await page.mouse.down();
  await page.mouse.move(pos.x + 103, pos.y + 23, { steps: 4 });
  await page.mouse.up();
  await expect(page.locator("#duration")).not.toHaveText("30:00");
  await page.locator("#end").press("ArrowLeft");
  await page.locator("#speed").press("ArrowRight");
  await expect(page.locator("output[for=speed]")).toHaveText("31 mph");
  await page.locator("#seek").click();
  await expect(page.locator("#current")).not.toHaveText("00:00");
  await page.locator("#reset").click();
  await expect(page.locator("#duration")).toHaveText("30:00");
  await expect(page.locator("#current")).toHaveText("00:00");
});
test("play a real MP3 stream and update the mix", async ({ page }) => {
  await page.locator("#play").click();
  await expect(page.locator("#play")).toHaveAttribute(
    "aria-label",
    "Pause storm",
    { timeout: 18000 },
  );
  await expect
    .poll(() => page.locator("audio").evaluate((a) => a.currentTime))
    .toBeGreaterThan(0);
  const outside = page.getByRole("switch", { name: "Outside filter" });
  await expect(outside).not.toBeChecked();
  const src = await page.locator("audio").getAttribute("src");
  for (const enabled of [true, false]) {
    const updated = page.waitForResponse(
      (response) =>
        response.request().method() === "PUT" &&
        response.request().postDataJSON().outside === enabled &&
        response.ok(),
    );
    await outside.click();
    await updated;
    await expect(outside).toBeChecked({ checked: enabled });
    await expect(page.locator("audio")).toHaveAttribute("src", src);
  }
  const update = page.waitForRequest(
    (r) => r.method() === "PUT" && r.postDataJSON().volume === 0,
  );
  await page.locator("#mute").click();
  await update;
  await page.locator("#repeat").click();
  await page.locator("#play").click();
  await expect(page.locator("audio")).not.toHaveAttribute("src");
});
test("mobile controls and timer", async ({ page }) => {
  for (const width of [320, 390, 768, 960, 1280, 1920]) {
    await page.setViewportSize({ width, height: 812 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByText("Outside filter", { exact: true }).click();
  await page.locator("#preset").click();
  await page.getByText("Gentle Drizzle").click();
  await expect(page.locator("#thunder")).toHaveValue("0");
  await expect(page.locator("#outside")).toBeChecked();
  await page.locator("#reset").click();
  await expect(page.locator("#outside")).not.toBeChecked();
  await page.locator("#sleep").selectOption("7200");
  await expect(page.locator("#repeat")).toHaveAttribute("aria-pressed", "true");
  await page.locator("#plus").click();
  await expect(page.locator("#map")).toHaveClass(/zoomed/);
  await page.locator("#center").click();
  await page.locator("#layers").click();
  await page.getByText("Rain radar").click();
  await expect(page.locator("#storm")).toBeHidden();
});
test("speaker selection and recovery after a reload", async ({ page }) => {
  await page.route("**/api/speakers", (r) =>
    r.fulfill({ json: [{ id: "studio", name: "Studio" }] }),
  );
  await page.route("**/api/play", async (r) => {
    const data = r.request().postDataJSON();
    expect(data.speaker).toBe("studio");
    expect(data.storm.outside).toBe(true);
    await r.continue({ postData: JSON.stringify({ ...data, speaker: null }) });
  });
  await page.locator("#outside").press("Space");
  await page.locator("#cast").click();
  await page.getByText("Studio").click();
  await page.locator("#play").click();
  await expect(page.locator("#play")).toHaveAttribute(
    "aria-label",
    "Pause storm",
  );
  const timerUpdate = page.waitForResponse(
    (response) =>
      response.request().method() === "PUT" &&
      response.request().postDataJSON().sleep > 0,
  );
  await page.locator("#sleep").selectOption("3600");
  await timerUpdate;
  await page.reload();
  await expect(page.locator("#sleep")).toHaveValue("3600");
  await expect(page.locator("#outside")).toBeChecked();
  await expect(page.locator("#cast")).toHaveText("Studio");
  await page.locator("#play").click();
  await expect(page.locator("#play")).toHaveAttribute(
    "aria-label",
    "Play storm",
  );
});
test("lightning preview, live strike and layer controls", async ({ page }) => {
  await expect(page.locator(".strike")).toHaveCount(3);
  await page.locator("#thunder").press("Home");
  await expect(page.locator(".strike")).toHaveCount(0);
  await page.locator("#thunder").press("End");
  await page.locator("#play").click();
  await expect(page.locator(".strike.live").first()).toBeVisible({
    timeout: 12000,
  });
  await page.locator("#layers").click();
  await page.getByText("Lightning strikes").click();
  await expect(page.locator("#lightning")).toBeHidden();
  await page.locator("#play").click();
});
test("a standalone player can start the live FLAC fallback", async ({ page }) => {
  const started = page.waitForResponse(
    (r) => r.url().endsWith("/api/play") && r.request().method() === "POST",
  );
  await page.locator("#play").click();
  const { id } = await (await started).json();
  await page.evaluate(async (id) => {
    const receiver = new Audio("/stream/" + id + ".flac");
    receiver.id = "receiver";
    receiver.muted = true;
    document.body.append(receiver);
    await receiver.play();
  }, id);
  await expect
    .poll(() => page.locator("#receiver").evaluate((a) => a.currentTime))
    .toBeGreaterThan(0.5);
  await page.locator("#play").click();
});
test("Cast errors leave playback stopped and explain why", async ({ page }) => {
  await page.route("**/api/speakers", (r) =>
    r.fulfill({ json: [{ id: "studio", name: "Studio" }] }),
  );
  await page.route("**/api/play", (r) =>
    r.fulfill({ status: 502, json: { detail: "Speaker is muted." } }),
  );
  await page.locator("#cast").click();
  await page.getByText("Studio").click();
  await expect(page.getByText("Press Play to start on Studio.")).toBeVisible();
  await page.locator("#play").click();
  await expect(page.getByText("Speaker is muted.")).toBeVisible();
  await expect(page.locator("#play")).toBeEnabled();
  await expect(page.locator("#play")).toHaveAttribute("aria-label", "Play storm");
});
