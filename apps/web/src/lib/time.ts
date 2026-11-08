import "@js-joda/timezone";
import { LocalDateTime, ZoneId, ZoneRulesProvider, ZonedDateTime, type ZoneOffset } from "@js-joda/core";

export type TimeResolution =
  | { kind: "resolved"; utc: string; offset: string }
  | { kind: "ambiguous"; offsets: string[] }
  | { kind: "nonexistent" }
  | { kind: "invalid"; message: string };

type TimezoneDataProvider = typeof ZoneRulesProvider & {
  getTzdbData?: () => { version?: unknown };
};

let bundledZoneIds: ReadonlySet<string> | undefined;

function hasBundledZoneId(timeZone: string): boolean {
  bundledZoneIds ??= new Set(ZoneId.getAvailableZoneIds());
  return bundledZoneIds.has(timeZone);
}

export function availableTimeZones(): string[] {
  const bundledZones = ZoneId.getAvailableZoneIds();
  const nativeZones = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
  return [...new Set([...bundledZones, ...nativeZones.filter(hasBundledZoneId)])].sort();
}

export function defaultTimeZone(): string {
  const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return availableTimeZones().includes(browserZone) ? browserZone : "UTC";
}

/** IANA release carried by the pinned timezone package used for civil-time conversion. */
export function bundledIanaVersion(): string {
  const version = (ZoneRulesProvider as TimezoneDataProvider).getTzdbData?.().version;
  return typeof version === "string" && version ? version : "unavailable";
}

function parseLocalDateTime(value: string): LocalDateTime {
  if (!value.includes("T")) {
    throw new Error("Enter a complete local date and time.");
  }
  return LocalDateTime.parse(value);
}

function utcString(local: LocalDateTime, zone: ZoneId, offset: ZoneOffset): string {
  return ZonedDateTime.ofStrict(local, offset, zone).toInstant().toString();
}

export function resolveLocalTime(localValue: string, timeZone: string, selectedOffset?: string): TimeResolution {
  try {
    const local = parseLocalDateTime(localValue);
    if (!hasBundledZoneId(timeZone)) {
      return { kind: "invalid", message: "Choose an IANA timezone identifier from the list." };
    }
    const zone = ZoneId.of(timeZone);
    const offsets = zone.rules().validOffsets(local);

    if (offsets.length === 0) {
      return { kind: "nonexistent" };
    }
    if (offsets.length > 1 && !selectedOffset) {
      return { kind: "ambiguous", offsets: offsets.map((offset) => offset.toString()) };
    }

    const offset = selectedOffset
      ? offsets.find((candidate) => candidate.toString() === selectedOffset)
      : offsets[0];
    if (!offset) {
      return { kind: "invalid", message: "Choose one of the offsets valid for this local time." };
    }
    return { kind: "resolved", utc: utcString(local, zone, offset), offset: offset.toString() };
  } catch (error) {
    return {
      kind: "invalid",
      message: error instanceof Error ? error.message : "The local time or timezone is invalid."
    };
  }
}

export function timeZoneLabel(timeZone: string, localValue: string): string {
  const resolution = resolveLocalTime(localValue, timeZone);
  const offset = resolution.kind === "resolved" ? resolution.offset : "offset needs confirmation";
  return `${timeZone.replaceAll("_", " ")} — ${formatUtcOffset(offset)}`;
}

/** Formats a js-joda offset for people without rendering the UTC zero offset as "UTCZ". */
export function formatUtcOffset(offset: string): string {
  if (offset === "Z") {
    return "UTC";
  }
  return /^[+-]\d{2}:\d{2}$/.test(offset) ? `UTC${offset}` : offset;
}
