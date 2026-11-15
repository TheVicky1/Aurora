import { describe, expect, it } from "vitest";
import { anchorPreviewClock, MAX_PREVIEW_EPOCH_MS, previewEpochMs, previewSpeeds } from "./preview-clock";

describe("Moon preview clock", () => {
  it.each(previewSpeeds)("advances continuously at %s×", speed => {
    const clock = { epochMs: 0, startedAt: 100, speed, seek: 0 };
    expect(previewEpochMs(clock, 600)).toBe(2 * speed * 3_600_000);
    expect(previewEpochMs(clock, 850)).toBe(3 * speed * 3_600_000);
  });

  it("changes speed and pauses without changing the current epoch", () => {
    const clock = { epochMs: 0, startedAt: 0, speed: 1, seek: 0 } as const;
    const faster = { ...anchorPreviewClock(clock, 500.125), speed: 8 } as const;
    expect(previewEpochMs(faster, 500.125)).toBe(previewEpochMs(clock, 500.125));
    const paused = { ...anchorPreviewClock(faster, 750), startedAt: null };
    expect(previewEpochMs(paused, 2000)).toBe(previewEpochMs(faster, 750));
  });

  it("stops advancing at the last supported UTC instant", () => {
    const clock = { epochMs: MAX_PREVIEW_EPOCH_MS - 1, startedAt: 0, speed: 8, seek: 0 } as const;
    expect(previewEpochMs(clock, 1)).toBe(MAX_PREVIEW_EPOCH_MS);
  });
});
