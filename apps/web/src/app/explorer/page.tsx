"use client";

import { useEffect, useRef, useState } from "react";
import { AuroraHeroLoader } from "@/components/explorer/AuroraHeroLoader";
import { BottomBar } from "@/components/explorer/BottomBar";
import { CandidateComparisonModal } from "@/components/explorer/CandidateComparisonModal";
import { GuidedModeModal } from "@/components/explorer/GuidedModeModal";
import { Header } from "@/components/explorer/Header";
import { LeftPanel } from "@/components/explorer/LeftPanel";
import { LunarEnvironment } from "@/components/explorer/LunarEnvironment";
import { RightInspector } from "@/components/explorer/RightInspector";
import { ExplorerProvider, useExplorer } from "@/lib/explorer/context";
import styles from "./explorer.module.css";

function ExplorerInner() {
  const [guidedWizardOpen, setGuidedWizardOpen] = useState<boolean>(false);
  const [comparisonModalOpen, setComparisonModalOpen] = useState<boolean>(false);

  const { state, setMode, toggleLeftPanel, toggleRightInspector } = useExplorer();
  const [mobilePanel, setMobilePanel] = useState<"mission" | "inspector" | null>(null);
  const [requirementsNavigation, setRequirementsNavigation] = useState(0);
  const [navigation, setNavigation] = useState<{ tab: "overview" | "terrain" | "illumination" }>();
  const panelTrigger = useRef<HTMLButtonElement | null>(null);
  const openGuided = () => { setMode("guided"); setGuidedWizardOpen(true); };
  const openEvidence = (trigger: HTMLButtonElement, tab: "overview" | "terrain" | "illumination") => {
    panelTrigger.current = trigger;
    if (!state.rightInspectorOpen) toggleRightInspector();
    setNavigation({ tab });
    setMobilePanel("inspector");
  };
  const closePanel = () => { setMobilePanel(null); panelTrigger.current?.focus(); };

  useEffect(() => {
    if ((mobilePanel === "mission" && !state.leftPanelOpen) ||
        (mobilePanel === "inspector" && !state.rightInspectorOpen)) {
      setMobilePanel(null);
      panelTrigger.current?.focus();
    }
  }, [mobilePanel, state.leftPanelOpen, state.rightInspectorOpen]);

  useEffect(() => {
    if (!mobilePanel || !window.matchMedia("(max-width: 1100px)").matches) return;
    const panel = document.getElementById(mobilePanel === "mission" ? "mission-panel" : "inspector-panel");
    if (panel && !panel.contains(document.activeElement)) panel.querySelector<HTMLElement>("button, select")?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !(event.target instanceof Element && event.target.closest("dialog"))) { setMobilePanel(null); panelTrigger.current?.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobilePanel]);

  return (
    <div className={styles.root} data-panel={mobilePanel ?? "none"}>
      <AuroraHeroLoader />
      <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Michroma&family=Space+Grotesk:wght@400;500;600;700&display=swap" />
      {/* Top Header */}
      <Header
        onOpenGuidedWizard={openGuided}
        onOpenComparisonModal={() => setComparisonModalOpen(true)}
        onSelectFixture={() => { panelTrigger.current = null; setMobilePanel("inspector"); }}
      />

      <nav className={styles.journey} aria-label="Mission workflow">
        <button type="button" onClick={() => document.getElementById("explorer-site-search")?.focus()}>Find a site</button>
        <button type="button" onClick={event => {
          panelTrigger.current = event.currentTarget;
          if (!state.leftPanelOpen) toggleLeftPanel();
          setRequirementsNavigation(value => value + 1);
          setMobilePanel("mission");
        }}>Set requirements</button>
        <button type="button" onClick={event => openEvidence(event.currentTarget, "overview")}>Review evidence</button>
      </nav>

      <main className={styles.viewport} aria-label="Lunar viewport">
        <LunarEnvironment onOpenTerrain={trigger => openEvidence(trigger, "terrain")} />
      </main>

      <nav className={styles.panelControls} aria-label="Workspace panels">
        <button aria-expanded={mobilePanel === "mission"} aria-controls="mission-panel" onClick={(event) => {
          panelTrigger.current = event.currentTarget;
          if (!state.leftPanelOpen) toggleLeftPanel();
          setMobilePanel(mobilePanel === "mission" ? null : "mission");
        }}>Mission controls</button>
        <button aria-expanded={mobilePanel === "inspector"} aria-controls="inspector-panel" onClick={(event) => {
          panelTrigger.current = event.currentTarget;
          if (!state.rightInspectorOpen) toggleRightInspector();
          setMobilePanel(mobilePanel === "inspector" ? null : "inspector");
        }}>Site Inspector</button>
      </nav>
      {mobilePanel && <button className={styles.panelDismiss} onClick={closePanel}>Return to Moon · Close panel</button>}
      <div className={styles.missionSlot}>
        <LeftPanel
          requirementsNavigation={requirementsNavigation}
          onReviewAssessment={trigger => openEvidence(trigger, "overview")}
          onOpenGuidedWizard={openGuided}
          onSelectFixture={() => setMobilePanel(current => current === "mission" ? "inspector" : current)}
        />
      </div>

      {/* Right Site Inspector Window */}
      <div className={styles.inspectorSlot}><RightInspector navigation={navigation} /></div>

      {/* Bottom Telemetry & Epoch Bar */}
      <BottomBar onOpenVisibility={trigger => openEvidence(trigger, "illumination")} />

      {/* Guided Walkthrough Wizard Modal */}
      <GuidedModeModal
        isOpen={guidedWizardOpen}
        onClose={() => setGuidedWizardOpen(false)}
      />

      {/* Candidate Comparison Matrix Modal */}
      <CandidateComparisonModal
        isOpen={comparisonModalOpen}
        onClose={() => setComparisonModalOpen(false)}
      />
    </div>
  );
}

export default function ExplorerPage() {
  return (
    <ExplorerProvider initialMode="explore">
      <ExplorerInner />
    </ExplorerProvider>
  );
}
