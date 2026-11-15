import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, expect, it, vi } from "vitest";
import { ExplorerProvider, useExplorer } from "@/lib/explorer/context";
import { BENCHMARK_MISSION_ANALYSIS, BENCHMARK_MISSION_SIMULATION, testSiteName } from "@/lib/explorer/data";
import { RightInspector } from "./RightInspector";
import { LeftPanel } from "./LeftPanel";
import { GuidedModeModal } from "./GuidedModeModal";
import fixture from "@/lib/explorer/fixtures/synthetic-g6-http.json";
import { G6CandidatePicker } from "./G6Assessment";
import { CandidateComparisonModal } from "./CandidateComparisonModal";

const descriptors = ["showModal", "close"].map(name => Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, name));
beforeAll(() => {
  // jsdom cannot establish a native top layer; real focus/keyboard behavior is
  // covered by the separate Chrome suite. These tests exercise shared state.
  Object.defineProperty(HTMLDialogElement.prototype, "showModal", { configurable: true, value() { this.setAttribute("open", ""); } });
  Object.defineProperty(HTMLDialogElement.prototype, "close", { configurable: true, value() { this.removeAttribute("open"); } });
});
afterAll(() => ["showModal", "close"].forEach((name, index) => {
  const descriptor = descriptors[index];
  if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor);
  else Reflect.deleteProperty(HTMLDialogElement.prototype, name);
}));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function Controls() {
  const explorer = useExplorer();
  return <>
    <button onClick={() => explorer.updateConstraints({
      maxSlopeDeg: 12, maxRoughnessM: 0.75, minIlluminationFraction: 0.6, maxContinuousDarknessHours: 24
    })}>Apply G6 verification defaults</button>
    <button onClick={() => explorer.updateConstraints({ maxSlopeDeg: 5 })}>Tighten test constraints</button>
    <button onClick={() => explorer.selectCandidate("CANDIDATE_MALAPERT_PLATEAU_C")}>Select test Malapert</button>
  </>;
}

it("keeps benchmark-only scores out of the backend Inspector and default comparison", () => {
  render(<ExplorerProvider><Controls /><RightInspector /><GuidedModeModal isOpen onClose={() => {}} /><CandidateComparisonModal isOpen onClose={() => {}} /></ExplorerProvider>);
  fireEvent.click(screen.getByRole("button", { name: "Tighten test constraints" }));
  const guided = screen.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  fireEvent.click(within(guided).getByRole("button", { name: /4.*Landing Sites/ }));
  expect(within(guided).getByRole("button", { name: /Shackleton/ })).toBeTruthy();
  expect(within(guided).queryByText("UNSUITABLE")).toBeNull();
  const inspector = screen.getByRole("complementary", { name: "Site Inspector Panel" });
  expect(within(inspector).getByText("Run an assessment to see results.")).toBeTruthy();
  expect(within(inspector).queryByText("UNSUITABLE")).toBeNull();
  const comparison = screen.getByRole("dialog", { name: "Map site comparison" });
  fireEvent.click(within(comparison).getByRole("button", { name: "Benchmark preview" }));
  const outcomeRow = within(comparison).getByText("Assessment Outcome").closest("tr")!;
  expect(within(outcomeRow).getAllByText("UNSUITABLE")).toHaveLength(2);
});

it("renders serialized M4/M5 benchmarks and clears them when candidate attribution changes", async () => {
  const id = "CANDIDATE_SHACKLETON_PEAK_A";
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.includes("MALAPERT")) return Response.json({ error: "No benchmark" }, { status: 404 });
    const result = url.includes("simulate") ? BENCHMARK_MISSION_SIMULATION[id] : BENCHMARK_MISSION_ANALYSIS[id];
    return Response.json({ result: structuredClone(result), capability_status: "BENCHMARK_ONLY", backend_live_connected: false });
  }));
  render(<ExplorerProvider><Controls /><RightInspector /></ExplorerProvider>);
  fireEvent.click(screen.getByRole("button", { name: "Approach" }));
  await screen.findByText("Approach Corridor Topography");
  expect(screen.queryByText(/existing adapter response cannot be verified/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Simulation" }));
  await screen.findByText(/BENCHMARK ONLY · Configuration/);
  fireEvent.click(screen.getByRole("button", { name: "Select test Malapert" }));
  await waitFor(() => expect(screen.queryByText(/BENCHMARK ONLY · Configuration/)).toBeNull());
  await screen.findByText(/No (simulation|approach) preview for this site/);
  fireEvent.click(screen.getByRole("button", { name: "Approach" }));
  await screen.findByText(/No (simulation|approach) preview for this site/);
  expect(screen.queryByText("Approach Corridor Topography")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Inspect Route" }));
  expect(screen.getByText(/Loading traverse preview/)).toBeTruthy();
});


it("renders one backend evaluation across Inspector, Guided Mode and comparison", async () => {
  const alpha = fixture.cases["SYNTHETIC-G6-ALPHA"];
  const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/capabilities")) return Response.json(fixture.capabilities);
    expect(JSON.parse(String(options?.body))).toEqual(alpha.request);
    const response = structuredClone(alpha.response);
    response.warnings.push("<img src=x onerror=alert(1)>");
    return Response.json(response);
  });
  vi.stubGlobal("fetch", fetcher);
  render(<ExplorerProvider><Controls /><G6CandidatePicker /><RightInspector />
    <GuidedModeModal isOpen onClose={() => {}} /><CandidateComparisonModal isOpen onClose={() => {}} />
  </ExplorerProvider>);
  const picker = screen.getByRole("combobox", { name: "Test site" });
  await within(picker).findByRole("option", { name: testSiteName(alpha.request.candidate_id) });
  fireEvent.change(picker, { target: { value: alpha.request.candidate_id } });
  const inspector = screen.getByRole("complementary", { name: "Site Inspector Panel" });
  const guided = screen.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  const comparison = screen.getByRole("dialog", { name: "Map site comparison" });
  fireEvent.click(within(comparison).getByRole("button", { name: "Benchmark preview" }));
  fireEvent.click(within(guided).getByRole("button", { name: /4.*Landing Sites/ }));
  // Set the documented backend defaults through the same applied configuration.
  const adjust = screen.getByRole("button", { name: "Apply G6 verification defaults" });
  fireEvent.click(adjust);
  fireEvent.click(within(inspector).getByRole("button", { name: "Run assessment" }));
  for (const surface of [inspector, guided, comparison]) {
    await within(surface).findByText("SUITABLE", { selector: "strong" });
    expect(within(surface).getAllByText("<img src=x onerror=alert(1)>").length).toBeGreaterThan(0);
    expect(surface.querySelector("img")).toBeNull();
  }
  expect(fetcher.mock.calls.filter(([url]) => url.endsWith("/evaluate"))).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Tighten test constraints" }));
  expect(within(inspector).queryByText("SUITABLE", { selector: "strong" })).toBeNull();
});


it("keeps map batch and individual G6 assessment distinct when they share a candidate ID", async () => {
  const candidate = fixture.cases["CANDIDATE_SHACKLETON_PEAK_A"];
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(fixture.capabilities)));
  render(<ExplorerProvider><G6CandidatePicker /><RightInspector /></ExplorerProvider>);
  const inspector = screen.getByRole("complementary", { name: "Site Inspector Panel" });
  const launch = await within(inspector).findByRole("button", { name: "Open test assessment" });
  expect(within(inspector).getByRole("button", { name: "Evaluate map sites" })).toBeTruthy();
  fireEvent.click(launch);
  expect(within(inspector).getByRole("button", { name: "Run assessment" })).toBeTruthy();
  expect(screen.getByRole<HTMLSelectElement>("combobox").value).toBe(candidate.request.candidate_id);
  expect(within(inspector).queryByRole("button", { name: "Evaluate map sites" })).toBeNull();
});

it("shares drafts, preserves category changes, and scopes requirements reset", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json(fixture.capabilities)));
  render(<ExplorerProvider><LeftPanel onOpenGuidedWizard={() => {}} /><RightInspector />
    <GuidedModeModal isOpen onClose={() => {}} /></ExplorerProvider>);
  const mission = screen.getByRole("complementary", { name: "Mission controls" });
  const guided = screen.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  const choose = within(mission).getByRole("combobox", { name: "Test site" });
  await within(choose).findByRole("option", { name: "Test Site Alpha" });
  fireEvent.change(choose, { target: { value: "SYNTHETIC-G6-ALPHA" } });
  fireEvent.click(within(mission).getByRole("button", { name: "Constraints" }));
  const coverage = "Minimum valid terrain coverage (%)";
  fireEvent.change(within(mission).getByRole("textbox", { name: coverage }), { target: { value: "85" } });
  fireEvent.click(within(guided).getByRole("button", { name: /^Step 3:/ }));
  expect(within(guided).getByRole<HTMLInputElement>("textbox", { name: coverage }).value).toBe("85");
  const run = screen.getByRole<HTMLButtonElement>("button", { name: "Run assessment" });
  expect(run.disabled).toBe(true);
  fireEvent.click(within(guided).getByRole("button", { name: "Apply requirements" }));
  expect(run.disabled).toBe(false);
  fireEvent.click(within(mission).getByRole("button", { name: "Mission" }));
  fireEvent.change(within(mission).getByRole("combobox", { name: "Mission category" }), { target: { value: "science_scout" } });
  const roughness = "Mean roughness threshold (m)";
  expect(within(guided).getByRole<HTMLInputElement>("textbox", { name: roughness }).value).toBe("0.35");
  fireEvent.click(within(mission).getByRole("button", { name: /Apply selected category/ }));
  expect(within(guided).getByRole<HTMLInputElement>("textbox", { name: roughness }).value).toBe("1.5");
  expect(within(guided).getByRole<HTMLInputElement>("textbox", { name: coverage }).value).toBe("85");
  fireEvent.click(within(guided).getByRole("button", { name: "Reset requirements" }));
  expect(within(guided).getByRole<HTMLInputElement>("textbox", { name: coverage }).value).toBe("90");
  expect(within(mission).getByRole<HTMLSelectElement>("combobox", { name: "Mission category" }).value).toBe("science_scout");
  expect((choose as HTMLSelectElement).value).toBe("SYNTHETIC-G6-ALPHA");
  expect(vi.mocked(fetch).mock.calls.every(([path]) => String(path).endsWith("/capabilities"))).toBe(true);
});


it("keeps benchmark terrain separate from G6 on the same candidate ID, and clears evidence before a no-data result", async () => {
  const id = "CANDIDATE_SHACKLETON_PEAK_A";
  const noData = "SYNTHETIC-G6-NODATA";
  vi.stubGlobal("fetch", vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith("/capabilities")) return Response.json(fixture.capabilities);
    const request = JSON.parse(String(options?.body));
    return Response.json(fixture.cases[request.candidate_id as keyof typeof fixture.cases].response);
  }));
  render(<ExplorerProvider><Controls /><G6CandidatePicker /><RightInspector /></ExplorerProvider>);
  const inspector = screen.getByRole("complementary", { name: "Site Inspector Panel" });
  const picker = screen.getByRole("combobox", { name: "Test site" });
  await within(picker).findByRole("option", { name: testSiteName(id) });
  fireEvent.click(within(inspector).getByRole("button", { name: "Terrain" }));
  expect(within(inspector).getByText("Benchmark Topography (illustrative)")).toBeTruthy();
  expect(within(inspector).getByText("Preset elevation (minimum / mean / maximum)")).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Apply G6 verification defaults" }));
  fireEvent.change(picker, { target: { value: id } });
  expect(within(inspector).getByText(/Awaiting evaluation/)).toBeTruthy();
  expect(within(inspector).queryByText("Preset elevation (minimum / mean / maximum)")).toBeNull();
  fireEvent.click(within(inspector).getByRole("button", { name: "Assessment" }));
  fireEvent.click(within(inspector).getByRole("button", { name: "Run assessment" }));
  await within(inspector).findByText("SUITABLE", { selector: "strong" });
  fireEvent.click(within(inspector).getByRole("button", { name: "Terrain" }));
  expect(within(inspector).getByText("100 / 0 / 100")).toBeTruthy();
  expect(within(inspector).queryByText("Elevation, vertical datum and DEM resolution")).toBeNull();

  fireEvent.change(picker, { target: { value: noData } });
  expect(within(inspector).queryByText("100 / 0 / 100")).toBeNull();
  fireEvent.click(within(inspector).getByRole("button", { name: "Assessment" }));
  fireEvent.click(within(inspector).getByRole("button", { name: "Run assessment" }));
  await within(inspector).findByText("INSUFFICIENT DATA", { selector: "strong" });
  fireEvent.click(within(inspector).getByRole("button", { name: "Terrain" }));
  expect(within(inspector).getByText(/No valid terrain measurements/)).toBeTruthy();
  expect(within(inspector).queryByText("Mean slope")).toBeNull();
});
