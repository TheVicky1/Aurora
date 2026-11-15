"use client";

import { useEffect, useMemo, useState } from "react";
import styles from "./workspace.module.css";
import { testSiteName } from "@/lib/explorer/data";
import { useExplorer } from "@/lib/explorer/context";
import { LUNAR_REGIONS } from "@/lib/explorer/data";

interface HeaderProps {
  onOpenGuidedWizard: () => void;
  onOpenComparisonModal: () => void;
  onSelectFixture?: () => void;
}

export function Header({
  onOpenGuidedWizard,
  onOpenComparisonModal,
  onSelectFixture
}: HeaderProps) {
  const {
    state,
    evaluatedCandidates,
    g6,
    selectG6Candidate,
    setMode,
    selectRegion,
    selectCandidate,
    setSearchQuery
  } = useExplorer();

  const [utcTime, setUtcTime] = useState("00:00:00 UTC");
  useEffect(() => {
    const update = () => setUtcTime(`${new Date().toISOString().substring(11, 19)} UTC`);
    update();
    const timer = setInterval(update, 1000);
    return () => clearInterval(timer);
  }, []);
  const [searchFocused, setSearchFocused] = useState<boolean>(false);
  const [internalQuery, setInternalQuery] = useState<string>("");

  // Filter search results
  const searchResults = useMemo(() => {
    if (!internalQuery.trim()) return [];
    const q = internalQuery.toLowerCase();
    const regions = LUNAR_REGIONS.filter(
      (r) =>
        r.name.toLowerCase().includes(q) ||
        r.features.some((f) => f.toLowerCase().includes(q))
    ).map((r) => ({
      type: "region" as const,
      id: r.id,
      title: r.name,
      subtitle: `Region · Lat ${r.centerLatDeg.toFixed(1)}°`
    }));

    const candidates = evaluatedCandidates.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q)
    ).map((c) => ({
      type: "candidate" as const,
      id: c.id,
      title: c.name,
      subtitle: `Candidate · Lat ${c.latitudeDeg.toFixed(2)}°`
    }));

    const fixtures = g6.fixtureIds
      .filter(id => id.toLowerCase().includes(q) || testSiteName(id).toLowerCase().includes(q) || "candidate site".includes(q) || "synthetic test site".includes(q))
      .map(id => ({
        type: "fixture" as const,
        id,
        title: testSiteName(id),
        subtitle: state.selectedCandidateId === id && g6.evaluation.status === "computed"
          ? `Candidate site · ${g6.evaluation.result.assessment.outcome}`
          : "Candidate site"
      }));
    return [...fixtures, ...regions, ...candidates].slice(0, 6);
  }, [internalQuery, evaluatedCandidates, g6.fixtureIds, g6.evaluation, state.selectedCandidateId]);

  const handleSelectSearchResult = (result: (typeof searchResults)[0]) => {
    if (result.type === "region") {
      selectRegion(result.id);
    } else if (result.type === "fixture") {
      selectG6Candidate(result.id);
      onSelectFixture?.();
    } else {
      selectCandidate(result.id);
    }
    setInternalQuery("");
    setSearchFocused(false);
  };

  return (
    <header className={styles.header}>
      <a href="/" className={styles.brand} title="Return to Aurora home">AURORA <span>Lunar Explorer</span></a>
      <div className={styles.search} onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setSearchFocused(false);
      }}>
        <input
          id="explorer-site-search"
          aria-label="Search lunar regions and landing candidates"
          type="search"
          value={internalQuery}
          onChange={(event) => { setInternalQuery(event.target.value); setSearchQuery(event.target.value); }}
          onFocus={() => setSearchFocused(true)}
          onKeyDown={(event) => {
            if (event.key === "Escape") setSearchFocused(false);
            if (event.key === "ArrowDown") { event.preventDefault(); event.currentTarget.parentElement?.querySelector<HTMLButtonElement>("button")?.focus(); }
          }}
          placeholder="Search sites & regions…"
          aria-expanded={searchFocused && searchResults.length > 0}
          aria-controls="site-search-results"
        />
        {searchFocused && searchResults.length > 0 && (
          <div id="site-search-results" className={styles.searchResults} aria-label="Matching sites">
            {searchResults.map((item) => (
              <button key={`${item.type}:${item.id}`} type="button" onClick={() => handleSelectSearchResult(item)}>
                <strong>{item.title}</strong><span>{item.subtitle}</span>
              </button>
            ))}
          </div>
        )}
      </div>
      <span className={styles.utcClock} aria-label="Current UTC time">{utcTime}</span>
      <nav className={styles.headerActions} aria-label="Explorer workflows">
        <button type="button" onClick={onOpenComparisonModal}>Compare <span>{state.comparisonCandidateIds.length || ""}</span></button>
        <div className={styles.modeGroup} aria-label="Workflow mode">
          <button type="button" aria-pressed={state.mode === "explore"} onClick={() => setMode("explore")}>Explore</button>
          <button type="button" aria-pressed={state.mode === "guided"} onClick={() => { setMode("guided"); onOpenGuidedWizard(); }}>Guided workflow</button>
        </div>
      </nav>
    </header>
  );
}
