import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, expect, it, vi } from "vitest";
import { ExplorerProvider, useExplorer } from "@/lib/explorer/context";
import { BENCHMARK_MISSION_ANALYSIS, BENCHMARK_MISSION_SIMULATION } from "@/lib/explorer/data";
import { RightInspector } from "./RightInspector";
import { GuidedModeModal } from "./GuidedModeModal";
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
    <button onClick={() => explorer.updateConstraints({ maxSlopeDeg: 5 })}>Tighten test constraints</button>
    <button onClick={() => explorer.selectCandidate("CANDIDATE_MALAPERT_PLATEAU_C")}>Select test Malapert</button>
  </>;
}

it("renders the same failed/withheld benchmark assessment in all integrated views", () => {
  render(<ExplorerProvider><Controls /><RightInspector /><GuidedModeModal isOpen onClose={() => {}} /><CandidateComparisonModal isOpen onClose={() => {}} /></ExplorerProvider>);
  fireEvent.click(screen.getByRole("button", { name: "Tighten test constraints" }));
  const guided = screen.getByRole("dialog", { name: "Guided Lunar Mission Planning" });
  fireEvent.click(within(guided).getByRole("button", { name: /4.*Landing Sites/ }));
  expect(within(guided).getByRole("button", { name: /Shackleton.*UNSUITABLE.*WITHHELD/ })).toBeTruthy();
  const inspector = screen.getByRole("complementary", { name: "Site Inspector Panel" });
  expect(within(inspector).getAllByText("UNSUITABLE").length).toBeGreaterThan(0);
  const comparison = screen.getByRole("dialog", { name: "Benchmark Candidate Preview (not Python G6)" });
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
  fireEvent.click(screen.getByRole("button", { name: "Approach (M4)" }));
  await screen.findByText("Approach Corridor Topography");
  expect(screen.queryByText(/existing adapter response cannot be verified/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Simulation (M5)" }));
  await screen.findByText(/BENCHMARK ONLY · Configuration/);
  fireEvent.click(screen.getByRole("button", { name: "Select test Malapert" }));
  await waitFor(() => expect(screen.queryByText(/BENCHMARK ONLY · Configuration/)).toBeNull());
  await screen.findByText(/No benchmark for this candidate/);
  fireEvent.click(screen.getByRole("button", { name: "Approach (M4)" }));
  await screen.findByText(/No benchmark for this candidate/);
  expect(screen.queryByText("Approach Corridor Topography")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Inspect Route" }));
  expect(screen.getByText(/Route unavailable: no explicit candidate association/)).toBeTruthy();
});
