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
const picker = scope => scope.getByRole("combobox", { name: "G6 synthetic verification candidate" });
const shackleton = "CANDIDATE_SHACKLETON_PEAK_A";
const alpha = "SYNTHETIC-G6-ALPHA";
const steep = "SYNTHETIC-G6-STEEP";
const noData = "SYNTHETIC-G6-NODATA";

async function run(scope, id, slope, outcome) {
  const pending = page.waitForResponse(response =>
    response.url() === new URL("/api/v1/assessments/g6/candidates/evaluate", origin).href &&
    response.request().method() === "POST");
  await scope.getByRole("button", { name: "Run G6 assessment" }).click();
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
  if (outcome !== "SUITABLE") assert.equal(body.assessment.suitability_score, null);
  await scope.getByText(outcome.replaceAll("_", " "), { exact: true }).waitFor();
}

try {
  await page.goto(new URL("/explorer", origin).href);
  await inspector.getByText(/Reference benchmark ·/).waitFor();
  await inspector.getByRole("button", { name: "Open G6 synthetic assessment" }).click();
  await run(inspector, shackleton, 10, "SUITABLE");
  await picker(mission).selectOption(alpha);
  await run(inspector, alpha, 10, "SUITABLE");
  await inspector.getByText("Terrain coverage: 100.0%", { exact: false }).waitFor();
  await inspector.getByText("Scientific validity and provenance").click();
  await inspector.getByText("SERVER_OWNED_SYNTHETIC_FIXTURE", { exact: true }).waitFor();

  await mission.getByRole("button", { name: "CONSTRAINTS", exact: true }).click();
  const slope = mission.getByRole("slider", { name: "Maximum allowable slope" });
  await slope.focus();
  await slope.press("Home");
  assert.equal(await slope.inputValue(), "0.5");
  await run(inspector, alpha, 0.5, "UNSUITABLE");
  await inspector.getByText("Suitability score: Withheld", { exact: true }).waitFor();

  for (let step = 0; step < 19; step++) await slope.press("ArrowRight");
  assert.equal(await slope.inputValue(), "10");
  await picker(mission).selectOption(steep);
  await run(inspector, steep, 10, "UNSUITABLE");

  await page.getByRole("button", { name: "Guided workflow" }).click();
  const guided = page.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  await guided.getByRole("button", { name: /4.*Landing Sites/ }).click();
  await guided.getByText("UNSUITABLE", { exact: true }).waitFor();
  await picker(guided).selectOption(noData);
  await run(guided, noData, 10, "INSUFFICIENT_DATA");
  await guided.getByText("Hard constraints: Undetermined", { exact: true }).waitFor();
  await guided.getByText("Observed Unknown", { exact: false }).first().waitFor();
  await guided.getByRole("button", { name: "Run G6 assessment" }).focus();
  for (let step = 0; step < 12; step++) {
    await page.keyboard.press("Tab");
    assert(await guided.evaluate(dialog => dialog.contains(dialog.ownerDocument.activeElement)), "Guided dialog lost focus");
  }
  await page.keyboard.press("Escape");
  await inspector.getByText("INSUFFICIENT DATA", { exact: true }).waitFor();
  await page.getByRole("button", { name: /^Compare/ }).click();
  const compare = page.getByRole("dialog");
  await compare.getByText("INSUFFICIENT DATA", { exact: true }).waitFor();
  await page.keyboard.press("Escape");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(new URL("/explorer", origin).href);
  await page.getByRole("searchbox").fill(alpha);
  await page.getByRole("button", { name: /SYNTHETIC-G6-ALPHA.*G6 synthetic verification/ }).click();
  await inspector.waitFor();
  assert(await inspector.evaluate(panel => panel.scrollWidth <= panel.clientWidth), "Mobile G6 Inspector overflowed");
  await run(inspector, alpha, 10, "SUITABLE");
  assert.deepEqual(errors, []);
  process.stdout.write("G6 browser workflow passed: 6 FastAPI assessments, threshold change, all fixture outcomes, shared views, keyboard and mobile search.\n");
} finally {
  await browser.close();
}
