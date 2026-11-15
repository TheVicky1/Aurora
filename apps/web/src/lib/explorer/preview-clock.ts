export const DEFAULT_PREVIEW_EPOCH_UTC = "2026-11-13T00:00:00Z";
export const MAX_PREVIEW_EPOCH_MS = Date.parse("9999-12-31T23:59:59.999Z");

export const previewSpeeds = [1, 2, 4, 8] as const;
export type PreviewSpeed = (typeof previewSpeeds)[number];

export interface PreviewClock {
  epochMs: number;
  startedAt: number | null;
  speed: PreviewSpeed;
  seek: number;
}

// At 1×, one real second advances the preview by four simulated hours.
const baseRate = (4 * 3_600_000) / 1_000;

export function previewEpochMs(clock: PreviewClock, now: number): number {
  const elapsed = clock.startedAt === null ? 0 : Math.max(0, now - clock.startedAt);
  return Math.min(MAX_PREVIEW_EPOCH_MS, clock.epochMs + elapsed * baseRate * clock.speed);
}

export function anchorPreviewClock(clock: PreviewClock, now: number): PreviewClock {
  return {
    ...clock,
    epochMs: previewEpochMs(clock, now),
    startedAt: clock.startedAt === null ? null : now
  };
}
