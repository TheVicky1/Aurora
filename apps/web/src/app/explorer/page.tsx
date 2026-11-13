"use client";

import { useState } from "react";
import { BottomBar } from "@/components/explorer/BottomBar";
import { CandidateComparisonModal } from "@/components/explorer/CandidateComparisonModal";
import { GuidedModeModal } from "@/components/explorer/GuidedModeModal";
import { Header } from "@/components/explorer/Header";
import { LeftPanel } from "@/components/explorer/LeftPanel";
import { LunarEnvironment } from "@/components/explorer/LunarEnvironment";
import { RightInspector } from "@/components/explorer/RightInspector";
import { ExplorerProvider } from "@/lib/explorer/context";
import styles from "./explorer.module.css";

function ExplorerInner() {
  const [guidedWizardOpen, setGuidedWizardOpen] = useState<boolean>(false);
  const [comparisonModalOpen, setComparisonModalOpen] = useState<boolean>(false);

  return (
    <div className={styles.root}>
      {/* Top Header */}
      <Header
        onOpenGuidedWizard={() => setGuidedWizardOpen(true)}
        onOpenComparisonModal={() => setComparisonModalOpen(true)}
      />

      {/* Main 3D WebGL / Canvas Viewport */}
      <main className={styles.viewport}>
        <LunarEnvironment />
      </main>

      {/* Left Control Center Panel */}
      <LeftPanel />

      {/* Right Site Inspector Window */}
      <RightInspector />

      {/* Bottom Telemetry & Epoch Bar */}
      <BottomBar />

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
