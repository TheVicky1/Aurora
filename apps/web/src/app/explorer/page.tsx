"use client";

import { useEffect, useRef, useState } from "react";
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

  const { state, toggleLeftPanel, toggleRightInspector } = useExplorer();
  const [mobilePanel, setMobilePanel] = useState<"mission" | "inspector" | null>(null);
  const [navigation, setNavigation] = useState<{ tab: "terrain" | "illumination" }>();
  const panelTrigger = useRef<HTMLButtonElement | null>(null);
  const closePanel = () => { setMobilePanel(null); panelTrigger.current?.focus(); };

  useEffect(() => {
    if (mobilePanel === "mission" && !state.leftPanelOpen) setMobilePanel(null);
    if (mobilePanel === "inspector" && !state.rightInspectorOpen) setMobilePanel(null);
  }, [mobilePanel, state.leftPanelOpen, state.rightInspectorOpen]);

  useEffect(() => {
    if (!mobilePanel) return;
    const panel = document.getElementById(mobilePanel === "mission" ? "mission-panel" : "inspector-panel");
    panel?.querySelector<HTMLElement>("button, select")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !(event.target instanceof Element && event.target.closest("dialog"))) { setMobilePanel(null); panelTrigger.current?.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobilePanel]);

  return (
    <div className={styles.root} data-panel={mobilePanel ?? "none"}>
      <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Michroma&family=Space+Grotesk:wght@400;500;600;700&display=swap" />
      {/* Top Header */}
      <Header
        onOpenGuidedWizard={() => setGuidedWizardOpen(true)}
        onOpenComparisonModal={() => setComparisonModalOpen(true)}
        onSelectFixture={() => { panelTrigger.current = null; setMobilePanel("inspector"); }}
      />

      {/* Main 3D WebGL / Canvas Viewport */}
      <main className={styles.viewport} aria-label="Lunar viewport">
        <LunarEnvironment onOpenTerrain={trigger => {
          panelTrigger.current = trigger;
          if (!state.rightInspectorOpen) toggleRightInspector();
          setNavigation({ tab: "terrain" });
          setMobilePanel("inspector");
        }} />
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
          onOpenGuidedWizard={() => setGuidedWizardOpen(true)}
          onSelectFixture={() => setMobilePanel(current => current === "mission" ? "inspector" : current)}
        />
      </div>

      {/* Right Site Inspector Window */}
      <div className={styles.inspectorSlot}><RightInspector navigation={navigation} /></div>

      {/* Bottom Telemetry & Epoch Bar */}
      <BottomBar onOpenVisibility={trigger => {
        panelTrigger.current = trigger;
        if (!state.rightInspectorOpen) toggleRightInspector();
        setNavigation({ tab: "illumination" });
        setMobilePanel("inspector");
      }} />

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
