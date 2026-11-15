"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode
} from "react";

import {
  DEFAULT_CONSTRAINTS,
  LANDING_CANDIDATES,
  LUNAR_REGIONS,
  MISSION_TYPE_PRESETS,
  ROVER_PROFILES
} from "./data";
import { formatMissionDraft, missionFieldKeys, parseMissionDraft, type MissionDraft, type MissionField } from "./mission-requirements";
import { parsePreviewEpochUtc, stepEpochUtc } from "./safety";
import { anchorPreviewClock, DEFAULT_PREVIEW_EPOCH_UTC, MAX_PREVIEW_EPOCH_MS, type PreviewClock, type PreviewSpeed } from "./preview-clock";
import { useG6Comparison } from "./useG6Comparison";
import { useG6Assessment } from "./useG6Assessment";
import type {
  CandidateAssessmentOutcome,
  ExplorerMode,
  ExplorerState,
  ExplorerViewMode,
  LandingCandidate,
  LunarRegion,
  MissionConstraints,
  MissionType,
  RoverProfileConfig,
  ScientificLayerId
} from "./types";

interface ExplorerContextValue {
  state: ExplorerState;
  g6: ReturnType<typeof useG6Assessment> & { fixtureIds: string[] };
  mapAssessment: ReturnType<typeof useG6Comparison> & { supportedIds: string[] };
  isG6Selected: boolean;
  selectG6Candidate: (id: string) => void;
  activeRegion: LunarRegion;
  selectedCandidate: LandingCandidate | null;
  candidatesInRegion: LandingCandidate[];
  evaluatedCandidates: LandingCandidate[];
  comparisonCandidates: LandingCandidate[];
  setMode: (mode: ExplorerMode) => void;
  setViewMode: (viewMode: ExplorerViewMode) => void;
  selectRegion: (regionId: string) => void;
  setMissionType: (missionType: MissionType) => void;
  updateConstraints: (constraints: Partial<MissionConstraints>) => void;
  requirements: {
    draft: MissionDraft;
    dirty: boolean;
    errors: Partial<Record<MissionField, string>>;
    edit: (key: MissionField, value: string) => void;
    apply: () => MissionField | undefined;
    discard: () => void;
    reset: () => void;
    applyTemplate: () => void;
  };
  selectRoverProfile: (profileId: string) => void;
  toggleLayer: (layerId: ScientificLayerId) => void;
  setLayerState: (layerId: ScientificLayerId, active: boolean) => void;
  selectCandidate: (candidateId: string | null) => void;
  toggleCompareCandidate: (candidateId: string) => void;
  previewClock: PreviewClock;
  setPreviewSpeed: (speed: PreviewSpeed) => void;
  setEpoch: (epochUtc: string) => void;
  stepPreviewEpoch: (hours: number) => void;
  setSimulatingEpoch: (simulating: boolean) => void;
  setSearchQuery: (query: string) => void;
  toggleLeftPanel: () => void;
  toggleRightInspector: () => void;
  resetToDefaults: () => void;
}

const ExplorerContext = createContext<ExplorerContextValue | null>(null);

/**
 * Dynamically evaluates candidate landing sites against active mission constraints.
 * Benchmark preview only; not the Python G6 scientific assessment. Enforces a two-stage gate: suitability scores are strictly null upon failure.
 */
export function evaluateCandidateUnderConstraints(
  baseCandidate: LandingCandidate,
  constraints: MissionConstraints
): LandingCandidate {
  if (!baseCandidate.isEvaluable) return {
    ...baseCandidate, suitabilityScore: null, hardConstraintsPassed: false,
    outcome: "INSUFFICIENT_DATA", assessmentSource: "CLIENT_PREVIEW_RESCORING"
  };
  const { maxSlopeDeg, maxRoughnessM, minIlluminationFraction, maxContinuousDarknessHours } =
    constraints;

  const failedConstraints: string[] = [];
  const constraintResults = baseCandidate.constraintResults.map((c) => {
    let observed = c.observedValue;
    let threshold = c.thresholdValue;
    let passed = c.status === "PASSED";
    let message = c.message;

    if (
      c.constraintId === "MAX_SLOPE" ||
      c.constraintId === "CONSTRAINT_MAX_SLOPE" ||
      c.name.toLowerCase().includes("slope")
    ) {
      threshold = maxSlopeDeg;
      observed = baseCandidate.terrainStats.maxSlopeDeg;
      passed = observed <= threshold;
      message = passed
        ? `Slope (${observed.toFixed(1)}°) is within ${threshold.toFixed(1)}° maximum limit.`
        : `Observed max slope ${observed.toFixed(1)}° exceeds limit ${threshold.toFixed(1)}°`;
      if (!passed) {
        failedConstraints.push(
          `Observed max slope ${observed.toFixed(1)}° exceeds limit ${threshold.toFixed(1)}°`
        );
      }
    } else if (
      c.constraintId === "MAX_ROUGHNESS" ||
      c.constraintId === "CONSTRAINT_MAX_ROUGHNESS" ||
      c.name.toLowerCase().includes("roughness")
    ) {
      threshold = maxRoughnessM;
      observed = baseCandidate.terrainStats.rmsRoughnessM;
      passed = observed <= threshold;
      message = passed
        ? `RMS roughness (${observed.toFixed(2)}m) is within ${threshold.toFixed(2)}m limit.`
        : `Observed RMS roughness ${observed.toFixed(2)}m exceeds limit ${threshold.toFixed(2)}m`;
      if (!passed) {
        failedConstraints.push(
          `Observed RMS roughness ${observed.toFixed(2)}m exceeds limit ${threshold.toFixed(2)}m`
        );
      }
    } else if (
      c.constraintId === "MIN_ILLUMINATION" ||
      c.constraintId === "CONSTRAINT_MIN_ILLUMINATION" ||
      c.name.toLowerCase().includes("illumination") ||
      c.name.toLowerCase().includes("sun visibility")
    ) {
      threshold = minIlluminationFraction;
      observed = baseCandidate.illuminationStats.sunVisibilityFraction;
      passed = observed >= threshold;
      message = passed
        ? `Sun visibility (${(observed * 100).toFixed(1)}%) meets ${(threshold * 100).toFixed(0)}% minimum threshold.`
        : `Sun visibility ${(observed * 100).toFixed(1)}% below required threshold ${(threshold * 100).toFixed(0)}%`;
      if (!passed) {
        failedConstraints.push(
          `Sun visibility ${(observed * 100).toFixed(1)}% below required threshold ${(threshold * 100).toFixed(0)}%`
        );
      }
    } else if (
      c.constraintId === "MAX_DARKNESS" ||
      c.constraintId === "CONSTRAINT_MAX_DARKNESS" ||
      c.name.toLowerCase().includes("darkness")
    ) {
      threshold = maxContinuousDarknessHours;
      observed = baseCandidate.illuminationStats.maxContinuousDarknessHours;
      passed = observed <= threshold;
      message = passed
        ? `Continuous darkness (${observed}h) is within ${threshold}h allowance.`
        : `Continuous darkness ${observed}h exceeds maximum allowance ${threshold}h`;
      if (!passed) {
        failedConstraints.push(
          `Continuous darkness ${observed}h exceeds maximum allowance ${threshold}h`
        );
      }
    }

    return {
      ...c,
      thresholdValue: threshold,
      observedValue: observed,
      status: (passed ? "PASSED" : "FAILED") as "PASSED" | "FAILED",
      message
    };
  });

  const hardConstraintsPassed = failedConstraints.length === 0;

  // STRICT G6 INVARIANT: If hard constraints fail, suitability score MUST BE NULL!
  let suitabilityScore: number | null;
  let outcome: CandidateAssessmentOutcome;
  let criterionScores: LandingCandidate["criterionScores"];

  // Stage 2: Weighted Preference Scoring (0.0 to 1.0)
  const sSlope = Math.max(
    0,
    1.0 - baseCandidate.terrainStats.meanSlopeDeg / Math.max(maxSlopeDeg, 1.0)
  );
  const sRough = Math.max(
    0,
    1.0 - baseCandidate.terrainStats.rmsRoughnessM / Math.max(maxRoughnessM, 0.1)
  );
  const sIllum = Math.min(1.0, baseCandidate.illuminationStats.sunVisibilityFraction);
  const sDark = Math.max(
    0,
    1.0 -
      baseCandidate.illuminationStats.maxContinuousDarknessHours /
        Math.max(maxContinuousDarknessHours, 1.0)
  );

  if (!hardConstraintsPassed) {
    outcome = "UNSUITABLE";
    suitabilityScore = null;
    criterionScores = [
      {
        criterionId: "TERRAIN_SLOPE_BENIGNITY",
        name: "Terrain Slope & Flatness",
        weight: 0.35,
        rawScore: Math.round(sSlope * 1000) / 10,
        weightedContribution: 0,
        rationale: `Disqualified: hard constraints failed (${failedConstraints.join("; ")})`
      },
      {
        criterionId: "ILLUMINATION_AVAILABILITY",
        name: "Solar Illumination Continuity",
        weight: 0.35,
        rawScore: Math.round(sIllum * 1000) / 10,
        weightedContribution: 0,
        rationale: `Disqualified: hard constraints failed (${failedConstraints.join("; ")})`
      },
      {
        criterionId: "SURFACE_ROUGHNESS_BENIGNITY",
        name: "Surface Roughness Hazard",
        weight: 0.15,
        rawScore: Math.round(sRough * 1000) / 10,
        weightedContribution: 0,
        rationale: `Disqualified: hard constraints failed (${failedConstraints.join("; ")})`
      },
      {
        criterionId: "DARKNESS_PERSISTENCE_LIMIT",
        name: "Darkness Tolerance",
        weight: 0.15,
        rawScore: Math.round(sDark * 1000) / 10,
        weightedContribution: 0,
        rationale: `Disqualified: hard constraints failed (${failedConstraints.join("; ")})`
      }
    ];
  } else {
    // G6 Weights: 35% slope, 35% illumination, 15% roughness, 15% darkness
    suitabilityScore =
      Math.round((0.35 * sSlope + 0.35 * sIllum + 0.15 * sRough + 0.15 * sDark) * 1000) / 1000;

    criterionScores = [
      {
        criterionId: "TERRAIN_SLOPE_BENIGNITY",
        name: "Terrain Slope & Flatness",
        weight: 0.35,
        rawScore: Math.round(sSlope * 1000) / 10,
        weightedContribution: Math.round(0.35 * sSlope * 1000) / 10,
        rationale: `Mean slope ${baseCandidate.terrainStats.meanSlopeDeg.toFixed(1)}° against limit ${maxSlopeDeg.toFixed(1)}°`
      },
      {
        criterionId: "ILLUMINATION_AVAILABILITY",
        name: "Solar Illumination Continuity",
        weight: 0.35,
        rawScore: Math.round(sIllum * 1000) / 10,
        weightedContribution: Math.round(0.35 * sIllum * 1000) / 10,
        rationale: `Sun visibility fraction ${(baseCandidate.illuminationStats.sunVisibilityFraction * 100).toFixed(1)}%`
      },
      {
        criterionId: "SURFACE_ROUGHNESS_BENIGNITY",
        name: "Surface Roughness Hazard",
        weight: 0.15,
        rawScore: Math.round(sRough * 1000) / 10,
        weightedContribution: Math.round(0.15 * sRough * 1000) / 10,
        rationale: `RMS roughness ${baseCandidate.terrainStats.rmsRoughnessM.toFixed(2)}m against limit ${maxRoughnessM.toFixed(2)}m`
      },
      {
        criterionId: "DARKNESS_PERSISTENCE_LIMIT",
        name: "Darkness Tolerance",
        weight: 0.15,
        rawScore: Math.round(sDark * 1000) / 10,
        weightedContribution: Math.round(0.15 * sDark * 1000) / 10,
        rationale: `Max continuous darkness ${baseCandidate.illuminationStats.maxContinuousDarknessHours}h against limit ${maxContinuousDarknessHours}h`
      }
    ];

    if (baseCandidate.illuminationStats.persistentShadowFraction > 0.05) {
      outcome = "CONDITIONALLY_SUITABLE";
    } else {
      outcome = "SUITABLE";
    }
  }

  return {
    ...baseCandidate,
    hardConstraintsPassed,
    failedConstraints,
    constraintResults,
    criterionScores,
    outcome,
    suitabilityScore,
    explanationSummary: hardConstraintsPassed ? "Reference preview under your applied requirements." : `Benchmark preview failed: ${failedConstraints.join("; ")}`,
    assessmentSource: "CLIENT_PREVIEW_RESCORING"
  };
}

const DEFAULT_LAYERS: Record<ScientificLayerId, boolean> = {
  elevation: true,
  slope: false,
  roughness: false,
  illumination: true,
  shadows: false,
  psr: true,
  traversability: false,
  obstacles: false,
  routes: true
};

export function ExplorerProvider({
  children,
  initialMode = "explore"
}: {
  children: ReactNode;
  initialMode?: ExplorerMode;
}) {
  const [mode, setMode] = useState<ExplorerMode>(initialMode);
  const [viewMode, setViewMode] = useState<ExplorerViewMode>("3d_globe");
  const [selectedRegionId, setSelectedRegionId] = useState<string>("REGION_SHACKLETON_RIM");
  const [missionType, setMissionType] = useState<MissionType>("crewed_outpost");
  const [constraints, setConstraints] = useState<MissionConstraints>(DEFAULT_CONSTRAINTS);
  const [draft, setDraft] = useState(() => formatMissionDraft(DEFAULT_CONSTRAINTS));
  const [requirementErrors, setRequirementErrors] = useState<Partial<Record<MissionField, string>>>({});
  const appliedDraft = useMemo(() => formatMissionDraft(constraints), [constraints]);
  const dirty = missionFieldKeys.some(key => draft[key] !== appliedDraft[key]);
  const [roverProfile, setRoverProfile] = useState<RoverProfileConfig>(ROVER_PROFILES[0]);
  const [activeLayers, setActiveLayers] = useState<Record<ScientificLayerId, boolean>>(DEFAULT_LAYERS);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(
    "CANDIDATE_SHACKLETON_PEAK_A"
  );
  const [g6CandidateId, setG6CandidateId] = useState<string | null>(null);
  const [selectedWaypointId] = useState<string | null>(null);
  const [comparisonCandidateIds, setComparisonCandidateIds] = useState<string[]>([
    "CANDIDATE_SHACKLETON_PEAK_A",
    "CANDIDATE_MALAPERT_PLATEAU_C"
  ]);
  const [previewClock, setPreviewClock] = useState<PreviewClock>({
    epochMs: Date.parse(DEFAULT_PREVIEW_EPOCH_UTC), startedAt: null, speed: 1, seek: 0
  });
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [leftPanelOpen, setLeftPanelOpen] = useState<boolean>(true);
  const [rightInspectorOpen, setRightInspectorOpen] = useState<boolean>(true);
  const [statusMessage, setStatusMessage] = useState<string>(
    "Reference preview"
  );

  const isG6Selected = g6CandidateId !== null && g6CandidateId === selectedCandidateId;
  const g6 = useG6Assessment(isG6Selected ? selectedCandidateId : null, constraints, dirty);

  const fixtureIds = useMemo(() => g6.capabilities?.supported_candidate_ids ?? [], [g6.capabilities]);

  const supportedMapIds = LANDING_CANDIDATES.map(candidate => candidate.id).filter(id => fixtureIds.includes(id));
  const mapComparison = useG6Comparison(supportedMapIds, constraints, g6.capabilities, g6.revision, true, dirty, true);

  const activeRegion = useMemo(() => {
    return (
      LUNAR_REGIONS.find((r) => r.id === selectedRegionId) ?? LUNAR_REGIONS[0]
    );
  }, [selectedRegionId]);

  const allEvaluatedCandidates = useMemo(() => {
    return LANDING_CANDIDATES.map((c) => evaluateCandidateUnderConstraints(c, constraints));
  }, [constraints]);

  const selectedCandidate = useMemo(() => {
    if (isG6Selected || !selectedCandidateId) return null;
    return allEvaluatedCandidates.find((c) => c.id === selectedCandidateId) ?? null;
  }, [selectedCandidateId, allEvaluatedCandidates, isG6Selected]);

  const candidatesInRegion = useMemo(() => {
    return allEvaluatedCandidates.filter((c) => c.regionId === selectedRegionId);
  }, [selectedRegionId, allEvaluatedCandidates]);

  const comparisonCandidates = useMemo(() => {
    return allEvaluatedCandidates.filter((c) => comparisonCandidateIds.includes(c.id));
  }, [comparisonCandidateIds, allEvaluatedCandidates]);

  const selectRegion = useCallback(
    (regionId: string) => {
      setG6CandidateId(null);
      setSelectedRegionId(regionId);
      const inRegion = allEvaluatedCandidates.filter((c) => c.regionId === regionId);
      if (inRegion.length > 0) {
        setSelectedCandidateId(inRegion[0].id);
      } else {
        setSelectedCandidateId(null);
      }
      setStatusMessage(`Loaded Lunar Region: ${regionId}`);
    },
    [allEvaluatedCandidates]
  );

  const commitRequirements = (next: MissionConstraints) => {
    setConstraints(next);
    setDraft(formatMissionDraft(next));
    setRequirementErrors({});
    setStatusMessage("Mission requirements applied");
  };

  const requirements: ExplorerContextValue["requirements"] = {
    draft,
    dirty,
    errors: requirementErrors,
    edit(key, value) {
      setDraft(previous => ({ ...previous, [key]: value }));
      setRequirementErrors(previous => ({ ...previous, [key]: undefined }));
    },
    apply() {
      const parsed = parseMissionDraft(draft);
      setRequirementErrors(parsed.errors);
      if (!parsed.values) return missionFieldKeys.find(key => parsed.errors[key]);
      commitRequirements(parsed.values);
    },
    discard() {
      setDraft(appliedDraft);
      setRequirementErrors({});
    },
    reset() {
      commitRequirements(DEFAULT_CONSTRAINTS);
    },
    applyTemplate() {
      const template = MISSION_TYPE_PRESETS.find(item => item.id === missionType);
      if (!template) return;
      const parsed = parseMissionDraft(formatMissionDraft({ ...constraints, ...template.recommendedConstraints }));
      if (parsed.values) commitRequirements(parsed.values);
    }
  };

  const updateConstraints = (changes: Partial<MissionConstraints>) => {
    const parsed = parseMissionDraft(formatMissionDraft({ ...constraints, ...changes }));
    if (parsed.values) commitRequirements(parsed.values);
  };

  const selectRoverProfile = useCallback((profileId: string) => {
    const prof = ROVER_PROFILES.find((p) => p.id === profileId);
    if (prof) {
      setRoverProfile(prof);
      setStatusMessage(`Rover Profile Active: ${prof.name}`);
    }
  }, []);

  const toggleLayer = useCallback((layerId: ScientificLayerId) => {
    setActiveLayers((prev) => ({
      ...prev,
      [layerId]: !prev[layerId]
    }));
  }, []);

  const setLayerState = useCallback((layerId: ScientificLayerId, active: boolean) => {
    setActiveLayers((prev) => ({
      ...prev,
      [layerId]: active
    }));
  }, []);

  const selectCandidate = useCallback((candidateId: string | null) => {
    const match = LANDING_CANDIDATES.find(candidate => candidate.id === candidateId);
    setG6CandidateId(null);
    setSelectedCandidateId(candidateId);
    if (candidateId) {
      setRightInspectorOpen(true);
      if (match) {
        setSelectedRegionId(match.regionId);
        setStatusMessage(`Selected Candidate: ${match.name}`);

      }
    }
  }, []);

  const selectG6Candidate = useCallback((id: string) => {
    if (!fixtureIds.includes(id)) return;
    setSelectedCandidateId(id);
    setG6CandidateId(id);
    setRightInspectorOpen(true);
    setStatusMessage("Synthetic test site");
  }, [fixtureIds]);

  const toggleCompareCandidate = useCallback((candidateId: string) => {
    setComparisonCandidateIds((prev) =>
      prev.includes(candidateId)
        ? prev.filter((id) => id !== candidateId)
        : [...prev, candidateId]
    );
  }, []);

  const toggleLeftPanel = useCallback(() => {
    setLeftPanelOpen((prev) => !prev);
  }, []);

  const toggleRightInspector = useCallback(() => {
    setRightInspectorOpen((prev) => !prev);
  }, []);

  const resetToDefaults = useCallback(() => {
    setG6CandidateId(null);
    setConstraints(DEFAULT_CONSTRAINTS);
    setDraft(formatMissionDraft(DEFAULT_CONSTRAINTS));
    setRequirementErrors({});
    setMissionType("crewed_outpost");
    setRoverProfile(ROVER_PROFILES[0]);
    setActiveLayers(DEFAULT_LAYERS);
    setSelectedRegionId("REGION_SHACKLETON_RIM");
    setSelectedCandidateId("CANDIDATE_SHACKLETON_PEAK_A");
    setStatusMessage("Reset to Baseline Polar Outpost Mission Parameters");
  }, []);

  const stepPreviewEpoch = useCallback((hours: number) => {
    const now = performance.now();
    setPreviewClock(previous => {
      const anchor = anchorPreviewClock(previous, now);
      const next = stepEpochUtc(new Date(anchor.epochMs).toISOString(), hours);
      return next ? { ...anchor, epochMs: Date.parse(next), seek: anchor.seek + 1 } : previous;
    });
  }, []);

  const state: ExplorerState = {
    mode,
    viewMode,
    selectedRegionId,
    missionType,
    constraints,
    roverProfile,
    activeLayers,
    selectedCandidateId,
    selectedWaypointId,
    comparisonCandidateIds,
    activeEpochUtc: new Date(previewClock.epochMs).toISOString(),
    isSimulatingEpoch: previewClock.startedAt !== null,
    searchQuery,
    leftPanelOpen,
    rightInspectorOpen,
    statusMessage
  };

  const contextValue: ExplorerContextValue = {
    state,
    g6: { ...g6, fixtureIds },
    mapAssessment: { ...mapComparison, supportedIds: supportedMapIds },
    isG6Selected,
    selectG6Candidate,
    activeRegion,
    selectedCandidate,
    candidatesInRegion,
    evaluatedCandidates: allEvaluatedCandidates,
    comparisonCandidates,
    setMode,
    setViewMode,
    selectRegion,
    setMissionType,
    updateConstraints,
    requirements,
    selectRoverProfile,
    toggleLayer,
    setLayerState,
    selectCandidate,
    toggleCompareCandidate,
    previewClock,
    setPreviewSpeed(speed) {
      const now = performance.now();
      setPreviewClock(previous => previous.speed === speed ? previous : {
        ...anchorPreviewClock(previous, now), speed
      });
    },
    setEpoch(epochUtc) {
      const parsed = parsePreviewEpochUtc(epochUtc);
      if (!parsed) return;
      const now = performance.now();
      setPreviewClock(previous => ({
        ...anchorPreviewClock(previous, now), epochMs: Date.parse(parsed), seek: previous.seek + 1
      }));
    },
    stepPreviewEpoch,
    setSimulatingEpoch(simulating) {
      const now = performance.now();
      setPreviewClock(previous => {
        if (simulating === (previous.startedAt !== null)) return previous;
        const anchor = anchorPreviewClock(previous, now);
        return { ...anchor, startedAt: simulating && anchor.epochMs < MAX_PREVIEW_EPOCH_MS ? now : null };
      });
    },
    setSearchQuery,
    toggleLeftPanel,
    toggleRightInspector,
    resetToDefaults
  };

  return (
    <ExplorerContext.Provider value={contextValue}>
      {children}
    </ExplorerContext.Provider>
  );
}

export function useExplorer() {
  const context = useContext(ExplorerContext);
  if (!context) {
    throw new Error("useExplorer must be used within an ExplorerProvider");
  }
  return context;
}
