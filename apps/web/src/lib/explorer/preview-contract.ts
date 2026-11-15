type Cell = [number, number];

export type ExplorerPreview = {
  candidate_id: string;
  source: "SYNTHETIC_EXPLORER_PREVIEW";
  terrain: number[][] | null;
  visibility: {
    epoch_utc: string;
    sun_fraction: number;
    darkness_seconds: number;
    psr_candidate: boolean;
    spatially_resolved: boolean;
  } | null;
  traverse: {
    path: Cell[];
    waypoints: [Cell, Cell];
    status: string;
    distance_m: number;
    duration_s: number;
    energy_wh: number;
  } | null;
};

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function range(value: unknown, min: number, max: number): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= min && value <= max;
}
function cell(value: unknown): value is Cell {
  return Array.isArray(value) && value.length === 2 &&
    value.every(axis => range(axis, 0, 59) && Number.isInteger(axis));
}

export function decodeExplorerPreview(value: unknown, candidateId: string): ExplorerPreview {
  if (!object(value) || value.candidate_id !== candidateId || value.source !== "SYNTHETIC_EXPLORER_PREVIEW") {
    throw new Error("Preview identity mismatch");
  }
  const { terrain, visibility, traverse } = value;
  if (terrain !== null && !(Array.isArray(terrain) && terrain.length === 20 &&
    terrain.every(row => Array.isArray(row) && row.length === 20 && row.every(height => range(height, -1000, 1000))))) {
    throw new Error("Invalid preview terrain");
  }
  if (visibility !== null && !(object(visibility) &&
    typeof visibility.epoch_utc === "string" && visibility.epoch_utc.endsWith("Z") &&
    Number.isFinite(Date.parse(visibility.epoch_utc)) && range(visibility.sun_fraction, 0, 1) &&
    range(visibility.darkness_seconds, 0, 31536000) && typeof visibility.psr_candidate === "boolean" &&
    typeof visibility.spatially_resolved === "boolean")) {
    throw new Error("Invalid preview visibility");
  }
  if (traverse !== null && !(terrain !== null && object(traverse) &&
    Array.isArray(traverse.path) && traverse.path.length <= 3600 && traverse.path.every(cell) &&
    Array.isArray(traverse.waypoints) && traverse.waypoints.length === 2 && traverse.waypoints.every(cell) &&
    typeof traverse.status === "string" && /^(FEASIBLE|MARGINAL|UNKNOWN|INFEASIBLE_(OBSTACLE|ENERGY|TIMEOUT|UNKNOWN_TERRAIN|NO_PATH))$/.test(traverse.status) &&
    [traverse.distance_m, traverse.duration_s, traverse.energy_wh].every(n => range(n, 0, 1e9)))) {
    throw new Error("Invalid preview traverse");
  }
  const preview = value as ExplorerPreview;
  return {
    candidate_id: candidateId,
    source: "SYNTHETIC_EXPLORER_PREVIEW",
    terrain: preview.terrain,
    visibility: preview.visibility && {
      epoch_utc: preview.visibility.epoch_utc,
      sun_fraction: preview.visibility.sun_fraction,
      darkness_seconds: preview.visibility.darkness_seconds,
      psr_candidate: preview.visibility.psr_candidate,
      spatially_resolved: preview.visibility.spatially_resolved
    },
    traverse: preview.traverse && {
      path: preview.traverse.path,
      waypoints: preview.traverse.waypoints,
      status: preview.traverse.status,
      distance_m: preview.traverse.distance_m,
      duration_s: preview.traverse.duration_s,
      energy_wh: preview.traverse.energy_wh
    }
  };
}
