import assert from "node:assert/strict";

const { chromium } = await import(process.env.AURORA_PLAYWRIGHT_MODULE || "playwright");
const origin = new URL(process.env.AURORA_WEB_ORIGIN || "http://127.0.0.1:3100");
if (!["127.0.0.1", "localhost"].includes(origin.hostname)) throw new Error("Local verification only");

const browser = await chromium.launch({ executablePath: process.env.AURORA_CHROME_PATH, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
page.setDefaultTimeout(8000);
const errors = [];
page.on("pageerror", error => errors.push(error.message));
const inspector = page.locator("#inspector-panel");
const mission = page.locator("#mission-panel");
const picker = scope => scope.getByRole("combobox", { name: "Test site" });
const shackleton = "CANDIDATE_SHACKLETON_PEAK_A";
const alpha = "SYNTHETIC-G6-ALPHA";
const steep = "SYNTHETIC-G6-STEEP";
const noData = "SYNTHETIC-G6-NODATA";

async function run(scope, id, slope, outcome, change) {
  const pending = page.waitForResponse(response =>
    response.url() === new URL("/api/v1/assessments/g6/candidates/evaluate", origin).href &&
    response.request().method() === "POST");
  await scope.getByRole("button", { name: "Run assessment" }).click();
  const response = await pending;
  assert.equal(response.status(), 200);
  const request = response.request().postDataJSON();
  assert.deepEqual(Object.keys(request).sort(), ["candidate_id", "requirements"]);
  assert.equal(Object.keys(request.requirements).length, 6);
  assert.equal(request.candidate_id, id);
  assert.equal(request.requirements.max_slope_deg, slope);
  const body = await response.json();
  assert.equal(body.scientific_validity, "SYNTHETIC_VERIFICATION_ONLY");
  assert.equal(body.assessment.outcome, outcome);
  if (change) {
    const [field, threshold, constraint, status] = change;
    assert.equal(request.requirements[field], threshold);
    const row = body.assessment.constraint_evaluations.find(item => item.constraint_id === constraint);
    assert.equal(row.threshold_value, threshold);
    assert.equal(row.status, status);
  }
  if (["UNSUITABLE", "INSUFFICIENT_DATA"].includes(outcome)) assert.equal(body.assessment.suitability_score, null);
  await scope.getByText(outcome.replaceAll("_", " "), { exact: true }).waitFor();
}

try {
  await page.goto(new URL("/explorer", origin).href);
  await inspector.getByText("Run an assessment to see results.", { exact: true }).waitFor();
  await inspector.getByRole("button", { name: "Open test assessment" }).click();
  await run(inspector, shackleton, 10, "SUITABLE");
  await picker(mission).selectOption(alpha);
  await run(inspector, alpha, 10, "SUITABLE");
  await inspector.getByText("Terrain coverage: 100.0%", { exact: false }).waitFor();
  await inspector.getByText("Scientific validity and provenance").click();
  await inspector.getByText("SERVER_OWNED_SYNTHETIC_FIXTURE", { exact: true }).waitFor();

  const source = page.getByRole("note", { name: "Terrain source and view" });
  for (const [view, label] of [
    ["Globe", "NASA LROC color imagery · visual reference"],
    ["Terrain Cutout", "Site terrain evidence"],
    ["2D Projection", "Illustrative 2D projection"]
  ]) {
    await page.getByRole("button", { name: view, exact: true }).click();
    await source.getByText(label, { exact: true }).waitFor();
    await source.getByText(/Synthetic terrain evidence/).waitFor();
    if (view === "Terrain Cutout") {
      await page.getByRole("img", { name: "Synthetic terrain elevation cutout" }).waitFor();
      await page.getByText(/Illustrative slope surface/).waitFor();
    }
  }
  await source.getByRole("button", { name: "Open Terrain Inspector" }).click();
  const terrain = inspector.getByRole("region", { name: "Candidate terrain evidence" });
  await terrain.getByText("100 / 0 / 100", { exact: true }).waitFor();
  await inspector.getByRole("button", { name: "Assessment", exact: true }).click();

  await mission.getByRole("button", { name: "Constraints", exact: true }).click();
  const edit = (label, value) => mission.getByRole("textbox", { name: label, exact: true }).fill(value);
  const apply = () => mission.getByRole("button", { name: "Apply requirements", exact: true }).click();
  const reset = () => mission.getByRole("button", { name: "Reset requirements", exact: true }).click();
  await edit("Maximum footprint slope (°)", "0");
  await apply();
  assert.equal(await mission.getByRole("textbox", { name: "Maximum footprint slope (°)" }).getAttribute("aria-invalid"), "true");
  assert(await inspector.getByRole("button", { name: "Run assessment" }).isDisabled());
  await inspector.getByText("Evaluated requirements").waitFor();
  await mission.getByRole("button", { name: "Discard edits", exact: true }).click();
  const cases = [
    ["Maximum footprint slope (°)", "0.5", 0.5, "UNSUITABLE", "max_slope_deg", 0.5, "C_MAX_SLOPE", "FAILED"],
    ["Mean roughness threshold (m)", "0.1", 10, "CONDITIONALLY_SUITABLE", "max_roughness_m", 0.1, "C_MAX_ROUGHNESS", "FAILED"],
    ["Minimum mean illumination (%)", "90", 10, "UNSUITABLE", "min_illumination_fraction", 0.9, "C_MIN_ILLUMINATION", "FAILED"],
    ["Maximum continuous darkness (h)", "0.5", 10, "UNSUITABLE", "max_continuous_darkness_seconds", 1800, "C_MAX_DARKNESS", "FAILED"],
    ["Minimum valid terrain coverage (%)", "100", 10, "SUITABLE", "min_terrain_coverage_fraction", 1, "C_MIN_TERRAIN_COVERAGE", "PASSED"],
    ["Minimum valid temporal illumination coverage (%)", "100", 10, "SUITABLE", "min_illumination_coverage_fraction", 1, "C_MIN_ILLUM_COVERAGE", "PASSED"]
  ];
  for (const [label, value, slope, outcome, ...change] of cases) {
    await edit(label, value);
    await apply();
    await run(inspector, alpha, slope, outcome, change);
    await reset();
  }
  await picker(mission).selectOption(steep);
  await run(inspector, steep, 10, "UNSUITABLE");

  await page.getByRole("button", { name: "Guided workflow" }).click();
  const guided = page.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  await guided.getByRole("button", { name: /4.*Landing Sites/ }).click();
  await guided.getByText("UNSUITABLE", { exact: true }).waitFor();
  await picker(guided).selectOption(noData);
  await run(guided, noData, 10, "INSUFFICIENT_DATA");
  await guided.getByText("Suitability score: Withheld", { exact: true }).waitFor();
  await guided.getByText("Constraint evidence", { exact: true }).click();
  await guided.getByText("Observed Unknown", { exact: false }).first().waitFor();
  await guided.getByRole("button", { name: "Run assessment" }).focus();
  for (let step = 0; step < 12; step++) {
    await page.keyboard.press("Tab");
    assert(await guided.evaluate(dialog => dialog.contains(dialog.ownerDocument.activeElement)), "Guided dialog lost focus");
  }
  await page.keyboard.press("Escape");
  await inspector.getByText("INSUFFICIENT DATA", { exact: true }).waitFor();
  await inspector.getByRole("button", { name: "Terrain", exact: true }).click();
  await terrain.getByText(/No valid terrain measurements/).waitFor();
  assert.equal(await terrain.getByText("100 / 0 / 100", { exact: true }).count(), 0);
  await inspector.getByRole("button", { name: "Assessment", exact: true }).click();
  await page.getByRole("button", { name: /^Compare/ }).click();
  const compare = page.getByRole("dialog");
  await compare.getByRole("button", { name: "Benchmark preview" }).click();
  await compare.getByText("INSUFFICIENT DATA", { exact: true }).first().waitFor();
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: /^Compare/ }).click();
  await compare.getByRole("button", { name: "Test sites", exact: true }).click();
  const matrix = compare.getByRole("region", { name: "Test site comparison" });
  for (const name of ["Test Site Alpha", "Shackleton Ridge Peak Alpha", "Missing Terrain Test"]) {
    await matrix.getByRole("checkbox", { name, exact: true }).check();
  }
  const comparisonRequests = [];
  page.on("request", request => {
    if (request.method() === "POST" && new URL(request.url()).pathname.endsWith("/g6/candidates/evaluate")) {
      comparisonRequests.push(request.postDataJSON());
    }
  });
  await matrix.getByRole("button", { name: "Run comparison" }).click();
  await matrix.getByRole("list", { name: "Synthetic score ordering" }).waitFor();
  assert.equal(comparisonRequests.length, 3);
  assert.deepEqual(comparisonRequests.map(request => request.candidate_id).sort(), [alpha, shackleton, noData].sort());
  for (const request of comparisonRequests) assert.deepEqual(request.requirements, comparisonRequests[0].requirements);
  await matrix.getByRole("article", { name: "Missing Terrain Test" }).getByText("INSUFFICIENT DATA", { exact: true }).waitFor();
  assert.equal(await matrix.getByRole("list", { name: "Synthetic score ordering" }).getByText("Missing Terrain Test", { exact: false }).count(), 0);
  await page.keyboard.press("Escape");

  await inspector.getByRole("button", { name: "Traverse", exact: true }).click();
  await inspector.getByText("No route preview for this site.", { exact: true }).waitFor();
  await inspector.getByRole("button", { name: "Deselect site" }).click();
  await inspector.getByText("Select a candidate to check route availability.", { exact: true }).waitFor();

  const capabilitiesUrl = new URL("/api/v1/assessments/g6/capabilities", origin).href;
  await page.route(capabilitiesUrl, route => route.fulfill({
    status: 503, json: { detail: { code: "g6-endpoint-missing" } }
  }));
  await page.goto(new URL("/explorer", origin).href);
  await mission.getByText("This simulator cannot run assessments.").waitFor();
  assert(await picker(mission).isDisabled());
  await page.getByRole("button", { name: "Set requirements", exact: true }).click();
  const draftSlope = mission.getByRole("textbox", { name: "Maximum footprint slope (°)" });
  await draftSlope.fill("3");
  await page.unroute(capabilitiesUrl);
  await mission.getByRole("button", { name: "Retry loading test sites" }).click();
  await picker(mission).getByRole("option", { name: "Test Site Alpha", exact: true }).waitFor({ state: "attached" });
  assert.equal(await draftSlope.inputValue(), "3");
  await picker(mission).selectOption(alpha);
  assert(await inspector.getByRole("button", { name: "Run assessment" }).isDisabled());
  await mission.getByRole("button", { name: "Apply requirements", exact: true }).click();
  await mission.getByRole("button", { name: "Continue to assessment", exact: true }).click();
  await run(inspector, alpha, 3, "UNSUITABLE");
  const decision = inspector.locator('[data-outcome="UNSUITABLE"]');
  await decision.getByText("Maximum Footprint Slope", { exact: true }).waitFor();
  await decision.getByText(/Observed 4.9 deg · Limit 3 deg/).waitFor();
  await decision.getByText("Suitability score: Withheld", { exact: true }).waitFor();


  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(new URL("/explorer", origin).href);
  await page.getByRole("searchbox").fill(alpha);
  await page.getByRole("button", { name: /Test Site Alpha.*(Candidate site|Synthetic test site)/ }).click();
  await inspector.waitFor();
  assert(await inspector.evaluate(panel => panel.scrollWidth <= panel.clientWidth), "Mobile G6 Inspector overflowed");
  await run(inspector, alpha, 10, "SUITABLE");
  assert.deepEqual(errors, []);
  process.stdout.write("G6 browser workflow passed: 12 individual and 3 comparison FastAPI assessments, all six editable thresholds, all fixture outcomes, shared views, outage recovery with draft preservation, keyboard and mobile search.\n");
} finally {
  await browser.close();
}
