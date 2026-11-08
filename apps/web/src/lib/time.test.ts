import { afterEach, describe, expect, it, vi } from "vitest";

import { availableTimeZones, bundledIanaVersion, formatUtcOffset, resolveLocalTime } from "@/lib/time";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("resolveLocalTime", () => {
  it("converts an ordinary local civil time to canonical UTC", () => {
    expect(resolveLocalTime("2026-11-13T01:30", "Asia/Kolkata")).toEqual({
      kind: "resolved",
      offset: "+05:30",
      utc: "2026-11-12T20:00:00Z"
    });
  });

  it("requires an explicit occurrence for a repeated daylight-saving local time", () => {
    expect(resolveLocalTime("2026-11-01T01:30", "America/New_York")).toEqual({
      kind: "ambiguous",
      offsets: ["-04:00", "-05:00"]
    });
    expect(resolveLocalTime("2026-11-01T01:30", "America/New_York", "-05:00")).toEqual({
      kind: "resolved",
      offset: "-05:00",
      utc: "2026-11-01T06:30:00Z"
    });
  });

  it("rejects a skipped daylight-saving local time", () => {
    expect(resolveLocalTime("2026-03-08T02:30", "America/New_York")).toEqual({ kind: "nonexistent" });
  });

  it("rejects an invalid timezone without falling back to a fixed offset", () => {
    expect(resolveLocalTime("2026-11-13T01:30", "Mars/Olympus_Mons")).toMatchObject({ kind: "invalid" });
    expect(resolveLocalTime("2026-11-13T01:30", "+05:30")).toMatchObject({ kind: "invalid" });
  });

  it("exposes a full IANA-compatible zone list from bundled rules", () => {
    expect(availableTimeZones()).toContain("Asia/Kolkata");
    expect(availableTimeZones()).toContain("America/New_York");
    expect(bundledIanaVersion()).toBe("2026f");
  });

  it("does not offer a browser-discovered zone that bundled rules cannot convert", () => {
    vi.spyOn(Intl, "supportedValuesOf").mockReturnValue(["Asia/Kolkata", "Mars/Olympus_Mons"] as never);
    expect(availableTimeZones()).toContain("Asia/Kolkata");
    expect(availableTimeZones()).not.toContain("Mars/Olympus_Mons");
  });

  it("uses a human-readable label for the UTC zero offset", () => {
    expect(formatUtcOffset("Z")).toBe("UTC");
    expect(formatUtcOffset("+05:30")).toBe("UTC+05:30");
    expect(formatUtcOffset("offset needs confirmation")).toBe("offset needs confirmation");
  });
});
