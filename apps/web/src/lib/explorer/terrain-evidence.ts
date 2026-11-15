import type { useExplorer } from "./context";

export function selectTerrainEvidence({ state, isG6Selected, selectedCandidate, g6 }: ReturnType<typeof useExplorer>) {
  if (isG6Selected && state.selectedCandidateId) {
    const candidateId = state.selectedCandidateId;
    const evaluation = g6.evaluation;
    if (evaluation.status === "computed" && evaluation.submitted.candidate_id === candidateId &&
        evaluation.result.assessment.candidate_id === candidateId) {
      return { source: "synthetic", candidateId, result: evaluation.result, submitted: evaluation.submitted } as const;
    }
    const status = !g6.request ? "No terrain data for this test site"
      : evaluation.status === "loading" ? "Evaluating fixture"
        : evaluation.status === "error" ? "Evaluation failed"
          : evaluation.status === "cancelled" ? "Evaluation cancelled" : "Awaiting evaluation";
    return { source: "pending", candidateId, status } as const;
  }
  if (selectedCandidate && selectedCandidate.id === state.selectedCandidateId) {
    return { source: "benchmark", candidateId: selectedCandidate.id, candidate: selectedCandidate } as const;
  }
  return { source: "none" } as const;
}
