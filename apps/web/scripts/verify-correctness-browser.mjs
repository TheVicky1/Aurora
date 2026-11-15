/* global document, innerWidth */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
const { chromium } = await import(process.env.AURORA_PLAYWRIGHT_MODULE || "playwright");
const origin = process.env.AURORA_WEB_ORIGIN || "http://127.0.0.1:3100";
if (!["127.0.0.1", "localhost"].includes(new URL(origin).hostname)) throw new Error("Local verification only");
const output = process.env.AURORA_BROWSER_OUTPUT || "/private/tmp/aurora-integration-verification";
fs.mkdirSync(output, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.AURORA_CHROME_PATH, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, timezoneId: "America/New_York" });
page.setDefaultTimeout(8000);
const checks = [], errors = [], requests = [], layouts = [];
const check = (label, value) => { assert(value, label); checks.push(label); };
page.on("pageerror", error => errors.push(error.message));
page.on("response", async response => {
  if (response.url().includes("/api/missions/")) requests.push({ url: response.url(), method: response.request().method(), status: response.status() });
});
const button = name => page.getByRole("button", { name, exact: true });
const mission = () => page.locator("#mission-panel");
const inspector = () => page.locator("#inspector-panel");
async function selectCandidate(query) {
  await page.getByRole("searchbox").fill(query);
  await page.getByRole("button", { name: new RegExp(`${query}.*Candidate · Lat`) }).click();
}
async function focusDialog(label) {
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  check(`${label} no dialog horizontal overflow`, await dialog.evaluate(element => element.scrollWidth <= element.clientWidth));
  for (let index = 0; index < 16; index++) {
    await page.keyboard.press("Tab");
    check(`${label} focus ${index}`, await dialog.evaluate(element => element.contains(document.activeElement)));
  }
  await page.keyboard.press("Escape");
  check(`${label} closes on Escape`, await dialog.count() === 0);
}
try {
  await page.goto(`${origin}/explorer`);
  await page.waitForFunction(() => document.querySelectorAll("canvas").length === 1);
  check("initial one canvas", await page.locator("canvas").count() === 1);
  await page.getByText("NASA LROC color imagery · visual reference", { exact: true }).waitFor();
  await page.getByText("LOLA visual relief", { exact: true }).waitFor();
  await page.locator("#aurora-hero-loader").waitFor({ state: "hidden" });
  const globe = page.locator("canvas");
  const screenshotGlobe = async () => {
    const bounds = await globe.boundingBox();
    check("globe canvas has dimensions", bounds && bounds.width > 0 && bounds.height > 0);
    return page.screenshot({ clip: bounds, animations: "disabled", caret: "hide" });
  };
  const initialGlobe = await screenshotGlobe();
  let previousGlobe = initialGlobe;
  for (const [label, epoch] of [
    ["Advance 6 hours", "2026-11-13T06:00:00Z"],
    ["Advance 24 hours", "2026-11-14T06:00:00Z"],
    ["Step back 6 hours", "2026-11-14T00:00:00Z"],
    ["Step back 24 hours", "2026-11-13T00:00:00Z"]
  ]) {
    await page.getByTitle(label, { exact: true }).click();
    await page.locator(`time[datetime="${new Date(epoch).toISOString()}"]`).waitFor();
    await page.waitForTimeout(650);
    const image = await screenshotGlobe();
    check(`${label} changes the rendered globe`, !image.equals(previousGlobe));
    previousGlobe = image;
  }
  check("reverse steps restore the original globe orientation", previousGlobe.equals(initialGlobe));
  await button("Find a site").click();
  check("journey focuses site search", await page.getByRole("searchbox").evaluate(element => element === document.activeElement));
  await button("Set requirements").click();
  await mission().getByRole("button", { name: "Constraints", exact: true, pressed: true }).waitFor();
  check("journey opens requirements", await mission().getByRole("textbox", { name: "Maximum footprint slope (°)", exact: true }).isVisible());
  await button("Review evidence").click();
  await inspector().getByRole("button", { name: "Overview", exact: true, pressed: true }).waitFor();
  check("journey opens evidence overview", await inspector().getByText(/Use Scoring to review/).isVisible());
  await button("2D Projection").click();
  const markers = page.locator("[data-map-site]");
  const scores = () => markers.evaluateAll(elements => elements.map(element => element.getAttribute("data-g6-score")));
  const alpha = "CANDIDATE_SHACKLETON_PEAK_A";
  const alphaMarker = markers.filter({ hasText: "Shackleton Ridge Peak Alpha" });
  const assessments = new Map();
  const payloads = [];
  const assessmentUrl = new URL("/api/v1/assessments/g6/candidates/evaluate", origin).href;
  // Read the real upstream response before Chromium can evict its body.
  const recordAssessment = async route => {
    const response = await route.fetch({ maxRedirects: 0 });
    if (response.ok()) {
      const request = route.request().postDataJSON();
      const { assessment } = await response.json();
      payloads.push(request);
      assessments.set(request.candidate_id, assessment);
    }
    await route.fulfill({ response });
  };
  await page.route(assessmentUrl, recordAssessment);
  async function verifyBatch(limit) {
    await page.waitForFunction(() => document.querySelectorAll("[data-g6-score]").length === 4);
    assert.equal(payloads.length, 4);
    assert.equal(new Set(payloads.map(request => request.candidate_id)).size, 4);
    assert(payloads.every(request => request.requirements.max_slope_deg === limit));
    for (const marker of await markers.all()) {
      const id = await marker.getAttribute("data-map-site");
      const row = assessments.get(id);
      assert(row, `Missing assessment response for ${id}`);
      assert.equal(await marker.getAttribute("data-g6-score"), String(row.suitability_score ?? "withheld"));
      await marker.click();
      await inspector().getByText(`Suitability score: ${row.suitability_score === null ? "Withheld" : `${row.suitability_score} / 100`}`, { exact: true }).first().waitFor();
      await inspector().getByText(`Terrain coverage: ${(row.spatial_coverage_fraction * 100).toFixed(1)}%`, { exact: false }).first().waitFor();
    }
  }
  assert.deepEqual(await scores(), [null, null, null, null]);
  await button("Evaluate map sites").click();
  await verifyBatch(10);
  const original = await scores();
  const originalAlpha = assessments.get(alpha);
  await button("Set requirements").click();
  const limit = mission().getByRole("textbox", { name: "Maximum footprint slope (°)", exact: true });
  await limit.fill("20");
  assert.deepEqual(await scores(), original, "Draft edits preserve the currently applied backend scores");
  assert.equal(payloads.length, 4);
  payloads.length = 0;
  await button("Apply requirements").click();
  await verifyBatch(20);
  const updatedAlpha = assessments.get(alpha);
  check("same-site backend score changes under a looser slope requirement", updatedAlpha.suitability_score > originalAlpha.suitability_score);
  check("changing the slope limit does not alter measured coverage", updatedAlpha.spatial_coverage_fraction === originalAlpha.spatial_coverage_fraction);
  await alphaMarker.click();
  await inspector().getByRole("button", { name: "Scoring", exact: true }).click();
  await inspector().getByRole("heading", { name: "Criterion scoring breakdown" }).waitFor();
  await page.getByRole("button", { name: /^Compare/ }).click();
  const mapComparison = page.getByRole("dialog", { name: "Map site comparison" });
  await mapComparison.getByRole("article", { name: "Shackleton Ridge Peak Alpha" })
    .getByText(`Suitability score: ${updatedAlpha.suitability_score} / 100`, { exact: true }).waitFor();
  check("comparison shares backend results without refetching", payloads.length === 4);
  await page.keyboard.press("Escape");
  await limit.fill("3");
  payloads.length = 0;
  await button("Apply requirements").click();
  await verifyBatch(3);
  await page.unroute(assessmentUrl, recordAssessment);
  const strictAlpha = assessments.get(alpha);
  check("failing the mandatory slope requirement withholds the same site's score",
    strictAlpha.suitability_score === null && strictAlpha.outcome === "UNSUITABLE");
  console.log("Shackleton live backend", {
    at10: originalAlpha.suitability_score, at20: updatedAlpha.suitability_score,
    at3: strictAlpha.outcome, terrainCoverage: updatedAlpha.spatial_coverage_fraction
  });
  await button("Globe").click();
  await page.reload();
  await page.waitForFunction(() => document.querySelectorAll("canvas").length === 1);
  const scientificPosts = [];
  page.on("request", request => {
    if (request.method() === "POST" && new URL(request.url()).pathname.startsWith("/api/")) scientificPosts.push(request.url());
  });
  await page.getByText("UTC preview settings", { exact: true }).click();
  const epochInput = page.getByRole("textbox", { name: "Preview epoch (UTC)" });
  await epochInput.fill("2026-02-29T00:00:00Z");
  await button("Set preview epoch").click();
  check("invalid UTC keeps focus", await epochInput.evaluate(input => input === document.activeElement && input.getAttribute("aria-invalid") === "true"));
  await epochInput.fill("2026-12-31T18:00:00Z");
  await button("Set preview epoch").click();
  await page.getByTitle("Advance 6 hours").click();
  await page.getByText("2027-01-01 00:00:00 UTC", { exact: true }).waitFor();
  const speedControls = page.getByRole("group", { name: "Preview speed" });
  check("preview starts at 1×", await speedControls.getByRole("button", { name: "1×", pressed: true }).isVisible());
  const readEpoch = async () => Date.parse(await page.locator("time[datetime]").getAttribute("datetime"));
  await button("Play preview").click();
  for (const speed of [1, 2, 4, 8]) {
    const speedButton = speedControls.getByRole("button", { name: `${speed}×` });
    await speedButton.click();
    await speedControls.getByRole("button", { name: `${speed}×`, pressed: true }).waitFor();
    await page.waitForTimeout(550);
    const firstEpoch = await readEpoch();
    const firstFrame = await screenshotGlobe();
    await page.waitForTimeout(250);
    const secondFrame = await screenshotGlobe();
    check(`${speed}× keeps the clock and rendered globe moving between old playback steps`,
      await readEpoch() > firstEpoch && !secondFrame.equals(firstFrame));
  }
  await button("Pause preview").click();
  const pausedEpoch = await readEpoch();
  const pausedFrame = await screenshotGlobe();
  await page.waitForTimeout(400);
  check("pausing holds the clock and rendered globe",
    await readEpoch() === pausedEpoch && (await screenshotGlobe()).equals(pausedFrame));
  await speedControls.getByRole("button", { name: "1×" }).click();

  await button("Open visibility information").click();
  await inspector().getByRole("region", { name: "Sun and Earth visibility availability" }).waitFor();
  await inspector().getByText("Mean Sun visibility", { exact: true }).waitFor();
  check("UTC preview sends no scientific POST", scientificPosts.length === 0);
  await page.getByText("UTC preview settings", { exact: true }).click();
  const canvas = await page.locator("canvas").elementHandle();
  await button("Approach").click();
  await inspector().getByText("Reference preview", { exact: true }).waitFor();
  check("candidate-specific approach preview visible", true);
  await button("Configure Mission").click();
  check("live M4 control is gated", await page.getByTitle("Live analysis requires an approved trajectory", { exact: true }).isDisabled());
  await button("Simulation").click();
  await inspector().getByText(/BENCHMARK ONLY · Configuration/).waitFor();
  await button("Configure Scenario").click();
  check("live M5 control is gated", await page.getByTitle("Live simulation requires an approved scenario", { exact: true }).isDisabled());
  check("M5 benchmark visible and qualified", true);
  await selectCandidate("Malapert");
  await inspector().getByText(/No (simulation|approach) preview for this site/).waitFor();
  check("M5 missing candidate unavailable", true);
  await button("Approach").click();
  await inspector().getByText(/No (simulation|approach) preview for this site/).waitFor();
  check("M4 missing candidate unavailable", true);
  await button("Inspect Route").click();
  await inspector().getByRole("img", { name: "Synthetic traverse grid" }).waitFor();
  check("traverse returns backend geometry", await inspector().getByText("Route outcome", { exact: true }).isVisible());
  for (const [tab, text] of [
    ["Terrain", "Benchmark Topography (illustrative)"],
    ["Sun & PSR", "Benchmark Solar Availability (not recomputed)"],
    ["Scoring", "Run an assessment to see results."],
    ["Audit", "Reference data for this site."],
    ["Traverse", "Rover mobility"],
    ["Overview", "Use Scoring to review"]
  ]) {
    await inspector().getByRole("button", { name: tab, exact: true }).click();
    check(`${tab} tab active`, await inspector().getByRole("button", { name: tab, exact: true }).getAttribute("aria-pressed") === "true");
    check(`${tab} content rendered`, await inspector().getByText(text, { exact: false }).first().isVisible());
  }
  await button("Constraints").click();
  await mission().getByRole("textbox", { name: "Maximum footprint slope (°)", exact: true }).fill("3");
  await mission().getByRole("button", { name: "Apply requirements", exact: true }).click();
  await button("Mission").click();
  await mission().getByRole("combobox", { name: "Mission category", exact: true }).selectOption({ index: 1 });
  await button("Constraints").click();
  check("category preserves custom constraints", await mission().getByRole("textbox", { name: "Maximum footprint slope (°)", exact: true }).inputValue() === "3");
  await button("Overview").click();
  await inspector().getByRole("button", { name: "Evaluate map sites", exact: true }).click();
  await inspector().getByText("UNSUITABLE", { exact: true }).waitFor();
  check("Inspector fails tightened constraints", true);
  await page.getByRole("button", { name: /^Compare/ }).click();
  const malapertCard = page.getByRole("dialog").getByRole("article", { name: "Malapert Massif High Plateau" });
  await malapertCard.getByText("UNSUITABLE", { exact: true }).waitFor();
  check("comparison shares evaluated failures", true);
  await focusDialog("desktop comparison");
  await button("Guided workflow").click();
  for (let index = 0; index < 3; index++) await button("Next Step →").click();
  await page.getByRole("dialog").getByText("Suitability score: Withheld", { exact: true }).waitFor();
  check("Guided shares failure and withheld score", true);
  await page.keyboard.press("Escape");
  await button("Guided workflow").click();
  await page.getByRole("button", { name: "Step 1: Mission Type" }).click();
  await page.getByRole("button", { name: "Apply selected category’s recommended constraints", exact: true }).click();
  await page.keyboard.press("Escape");
  check("explicit template applies recommendations", await mission().getByRole("textbox", { name: "Maximum footprint slope (°)", exact: true }).inputValue() !== "3");
  await inspector().getByRole("button", { name: "Evaluate map sites again", exact: true }).and(page.locator(":enabled")).waitFor();
  scientificPosts.length = 0;
  await button("Rover").click();
  const rover = mission().getByRole("combobox", { name: "Rover profile preview", exact: true });
  await rover.selectOption({ index: 1 }); const roverValue = await rover.inputValue();
  await page.getByTitle("Collapse Panel").click(); await button("Open mission controls").click();
  check("rover survives panel collapse", await rover.inputValue() === roverValue);
  check("rover profile preview remains available", await rover.isEnabled());
  await button("Layers").click();
  await mission().getByText("No overlays for this view.", { exact: true }).waitFor();
  check("layer panel omits internal phase labels", !/\b[GM]\d+\b/.test(await mission().innerText()));
  const terrainSource = page.getByRole("note", { name: "Terrain source and view" });
  for (const mode of ["Globe", "Terrain Cutout", "2D Projection"]) {
    await button(mode).click();
    check(`${mode} points to the traverse preview`, await terrainSource.getByText("Traverse preview in Site Inspector", { exact: true }).isVisible());
  }
  await button("Guided workflow").click();
  const mobilityDialog = page.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  await mobilityDialog.getByRole("button", { name: /^Step 5:/ }).click();
  await mobilityDialog.getByRole("img", { name: "Synthetic traverse grid" }).waitFor();
  check("Guided Mode shares route availability", await mobilityDialog.getByText("Route outcome", { exact: true }).isVisible());
  await page.keyboard.press("Escape");
  check("rover and viewport previews send no scientific POST", scientificPosts.length === 0);
  for (let index = 0; index < 30; index++) await button(["Globe", "Terrain Cutout", "2D Projection"][index % 3]).click();
  check("same canvas after mode and state transitions", await canvas.evaluate(element => element === document.querySelector("canvas")));
  await button("Globe").click();
  for (const title of ["Zoom In", "Zoom Out", "Reset View to Lunar South Pole"]) await page.getByTitle(title, { exact: true }).click();
  const epoch = await page.locator("time[datetime]").getAttribute("datetime"); await page.getByTitle("Advance 6 hours", { exact: true }).click();
  check("UTC epoch advances exactly six hours", Date.parse(await page.locator("time[datetime]").getAttribute("datetime")) - Date.parse(epoch) === 21600000);
  await page.getByText("UTC preview settings", { exact: true }).click();
  await epochInput.fill("2026-11-01T00:00:00Z");
  await button("Set preview epoch").click();
  await page.getByText("UTC preview settings", { exact: true }).click();
  const dstStart = await page.locator("time[datetime]").getAttribute("datetime");
  await page.getByTitle("Advance 6 hours", { exact: true }).click();
  const dstEnd = await page.locator("time[datetime]").getAttribute("datetime");
  check("UTC controls cross New York DST with exact elapsed time", dstStart === "2026-11-01T00:00:00.000Z" && dstEnd === "2026-11-01T06:00:00.000Z");
  check("browser DST test actually spans offset change", await page.evaluate(([start, end]) => new Date(start).getTimezoneOffset() !== new Date(end).getTimezoneOffset(), [dstStart, dstEnd]));
  // Explicit fault injection. This is browser error-path evidence, not a real backend fault.
  await page.route("**/api/missions/analyze?*", route => route.fulfill({ status: 502, contentType: "application/json", body: JSON.stringify({ error: "Injected integration test failure" }) }));
  await button("Approach").click();
  await inspector().getByText("Could not load the approach preview.", { exact: true }).waitFor();
  check("API error visible without successful fallback", true);
  await page.unroute("**/api/missions/analyze?*");
  await selectCandidate("Shackleton");
  await inspector().getByText("Reference preview", { exact: true }).waitFor();
  // Delay a real benchmark response, then change candidates. No scientific response invented.
  await page.route("**/api/missions/analyze?*", async route => {
    const response = await route.fetch();
    if (route.request().url().includes("SHACKLETON")) await new Promise(resolve => setTimeout(resolve, 600));
    try { await route.fulfill({ response }); } catch { /* Abort after candidate switch is expected. */ }
  });
  await button("Overview").click(); await button("Approach").click();
  await selectCandidate("Malapert"); await page.waitForTimeout(850);
  check("late response cannot overwrite selected candidate", (await inspector().locator("h2").innerText()).includes("Malapert") && (await inspector().innerText()).includes("No approach preview for this site."));
  await page.unroute("**/api/missions/analyze?*");
  check("no automatic live POST", requests.every(request => request.method === "GET"));
  for (const [width, height] of [[1440, 900], [1280, 800], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height }); await page.goto(`${origin}/explorer`);
    await page.waitForFunction(() => document.querySelectorAll("canvas").length === 1);
    await page.evaluate(() => document.fonts.ready);
    for (const [mode, label] of [["Globe", "globe"], ["Terrain Cutout", "terrain"], ["2D Projection", "projection"]]) {
      await button(mode).click();
      if (mode === "Terrain Cutout") await page.getByRole("img", { name: "Synthetic terrain elevation cutout" }).waitFor();
      const dimensions = await page.locator("canvas").boundingBox();
      check(`${width} ${mode} canvas visibility`, mode === "Globe" ? Boolean(dimensions && dimensions.width > 100 && dimensions.height > 100) : dimensions === null);
      check(`${width} ${mode} one canvas`, await page.locator("canvas").count() === 1);
      check(`${width} ${mode} no horizontal overflow`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      check(`${width} ${mode} canvas within viewport`, dimensions === null || dimensions.x >= 0 && dimensions.y >= 0 && dimensions.x + dimensions.width <= width + 1 && dimensions.y + dimensions.height <= height + 1);
      layouts.push({ width, height, mode, dimensions });
      await page.screenshot({ path: path.join(output, `${width}x${height}-${label}.png`) });
    }
    if (width <= 1100) {
      await button("Mission controls").click(); await button("Rover").click();
      await mission().getByRole("combobox", { name: "Rover profile preview", exact: true }).selectOption({ index: 1 });
      const mobileRover = await mission().getByRole("combobox", { name: "Rover profile preview", exact: true }).inputValue();
      await page.screenshot({ path: path.join(output, `${width}x${height}-mission.png`) });
      await page.getByRole("button", { name: /Return to Moon/ }).click(); await button("Mission controls").click();
      check(`${width} mobile panel retains rover`, await mission().getByRole("combobox", { name: "Rover profile preview", exact: true }).inputValue() === mobileRover);
      await page.keyboard.press("Escape");
      check(`${width} Escape restores panel-trigger focus`, await button("Mission controls").evaluate(element => element === document.activeElement));
      await button("Site Inspector").click();
      await inspector().getByRole("button", { name: "Simulation", exact: true }).click();
      await inspector().getByText(/BENCHMARK ONLY · Configuration/).waitFor();
      await page.screenshot({ path: path.join(output, `${width}x${height}-inspector.png`) });
      await page.getByRole("button", { name: /Return to Moon/ }).click();
      await button("Globe").click();
      check(`${width} mobile transition preserves canvas`, await page.locator("canvas").count() === 1);
    }
    await page.getByRole("button", { name: /^Compare/ }).click(); await focusDialog(`${width} comparison`);
    await button("Guided workflow").click(); await focusDialog(`${width} guided`);
  }
  await page.goto(`${origin}/planner`); check("Planner remains available", await page.locator("h1").count() > 0);
  await page.goto(`${origin}/contact`); check("contact routing retained", await page.locator('form[action*="formsubmit.co"]').count() === 1);
  await page.goto(`${origin}/`); check("marketing remains available", /aurora/i.test(await page.title()));
  check("no uncaught browser exceptions", errors.length === 0);
} finally {
  fs.writeFileSync(path.join(output, "report.json"), JSON.stringify({ checks, errors, requests, layouts }, null, 2));
  await browser.close();
}
console.log(JSON.stringify({ assertions: checks.length, errors, output }, null, 2));