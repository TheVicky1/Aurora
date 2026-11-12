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
  ROVER_PROFILES
} from "./data";
import type {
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
  activeRegion: LunarRegion;
  selectedCandidate: LandingCandidate | null;
  candidatesInRegion: LandingCandidate[];
  comparisonCandidates: LandingCandidate[];
  setMode: (mode: ExplorerMode) => void;
  setViewMode: (viewMode: ExplorerViewMode) => void;
  selectRegion: (regionId: string) => void;
  setMissionType: (missionType: MissionType) => void;
  updateConstraints: (constraints: Partial<MissionConstraints>) => void;
  selectRoverProfile: (profileId: string) => void;
  toggleLayer: (layerId: ScientificLayerId) => void;
  setLayerState: (layerId: ScientificLayerId, active: boolean) => void;
  selectCandidate: (candidateId: string | null) => void;
  toggleCompareCandidate: (candidateId: string) => void;
  setEpoch: (epochUtc: string) => void;
  setSimulatingEpoch: (simulating: boolean) => void;
  setSearchQuery: (query: string) => void;
  toggleLeftPanel: () => void;
  toggleRightInspector: () => void;
  resetToDefaults: () => void;
}

const ExplorerContext = createContext<ExplorerContextValue | null>(null);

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
  const [roverProfile, setRoverProfile] = useState<RoverProfileConfig>(ROVER_PROFILES[0]);
  const [activeLayers, setActiveLayers] = useState<Record<ScientificLayerId, boolean>>(DEFAULT_LAYERS);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(
    "CANDIDATE_SHACKLETON_PEAK_A"
  );
  const [selectedWaypointId] = useState<string | null>(null);
  const [comparisonCandidateIds, setComparisonCandidateIds] = useState<string[]>([
    "CANDIDATE_SHACKLETON_PEAK_A",
    "CANDIDATE_MALAPERT_PLATEAU_C"
  ]);
  const [activeEpochUtc, setActiveEpochUtc] = useState<string>("2026-11-13T00:00:00Z");
  const [isSimulatingEpoch, setIsSimulatingEpoch] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [leftPanelOpen, setLeftPanelOpen] = useState<boolean>(true);
  const [rightInspectorOpen, setRightInspectorOpen] = useState<boolean>(true);
  const [statusMessage, setStatusMessage] = useState<string>("AURORA SIMULATOR // READY");

  const activeRegion = useMemo(() => {
    return (
      LUNAR_REGIONS.find((r) => r.id === selectedRegionId) ?? LUNAR_REGIONS[0]
    );
  }, [selectedRegionId]);

  const selectedCandidate = useMemo(() => {
    if (!selectedCandidateId) return null;
    return LANDING_CANDIDATES.find((c) => c.id === selectedCandidateId) ?? null;
  }, [selectedCandidateId]);

  const candidatesInRegion = useMemo(() => {
    return LANDING_CANDIDATES.filter((c) => c.regionId === selectedRegionId);
  }, [selectedRegionId]);

  const comparisonCandidates = useMemo(() => {
    return LANDING_CANDIDATES.filter((c) => comparisonCandidateIds.includes(c.id));
  }, [comparisonCandidateIds]);

  const selectRegion = useCallback((regionId: string) => {
    setSelectedRegionId(regionId);
    const inRegion = LANDING_CANDIDATES.filter((c) => c.regionId === regionId);
    if (inRegion.length > 0) {
      setSelectedCandidateId(inRegion[0].id);
    } else {
      setSelectedCandidateId(null);
    }
    setStatusMessage(`Loaded Lunar Region: ${regionId}`);
  }, []);

  const updateConstraints = useCallback((newConstraints: Partial<MissionConstraints>) => {
    setConstraints((prev) => ({ ...prev, ...newConstraints }));
    setStatusMessage("Mission Constraints Updated — Re-evaluating Candidate Suitability");
  }, []);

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
    setSelectedCandidateId(candidateId);
    if (candidateId) {
      setRightInspectorOpen(true);
      const match = LANDING_CANDIDATES.find((c) => c.id === candidateId);
      if (match) {
        setSelectedRegionId(match.regionId);
        setStatusMessage(`Selected Candidate: ${match.name}`);
      }
    }
  }, []);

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
    setConstraints(DEFAULT_CONSTRAINTS);
    setRoverProfile(ROVER_PROFILES[0]);
    setActiveLayers(DEFAULT_LAYERS);
    setSelectedRegionId("REGION_SHACKLETON_RIM");
    setSelectedCandidateId("CANDIDATE_SHACKLETON_PEAK_A");
    setStatusMessage("Reset to Baseline Polar Outpost Mission Parameters");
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
    activeEpochUtc,
    isSimulatingEpoch,
    searchQuery,
    leftPanelOpen,
    rightInspectorOpen,
    statusMessage
  };

  const contextValue: ExplorerContextValue = {
    state,
    activeRegion,
    selectedCandidate,
    candidatesInRegion,
    comparisonCandidates,
    setMode,
    setViewMode,
    selectRegion,
    setMissionType,
    updateConstraints,
    selectRoverProfile,
    toggleLayer,
    setLayerState,
    selectCandidate,
    toggleCompareCandidate,
    setEpoch: setActiveEpochUtc,
    setSimulatingEpoch: setIsSimulatingEpoch,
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
