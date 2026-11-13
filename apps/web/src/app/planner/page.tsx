"use client";

import { FormEvent, type JSX, useEffect, useMemo, useState } from "react";

import type { CapabilityResponse, SimulationRequest } from "@/generated/simulator-contracts";
import { getCapabilities, submitSimulation, type SubmissionOutcome } from "@/lib/api";
import { assertSimulationRequest } from "@/lib/contract";
import {
  availableTimeZones,
  bundledIanaVersion,
  defaultTimeZone,
  formatUtcOffset,
  resolveLocalTime,
  timeZoneLabel,
  type TimeResolution
} from "@/lib/time";

type FormValues = {
  latitude: string;
  longitude: string;
  datumElevation: string;
  height: string;
  localTime: string;
  timeZone: string;
  offset: string;
  mission: SimulationRequest["mission"]["id"];
  duration: string;
  stepSeconds: string;
};

const initialValues: FormValues = {
  latitude: "-89.5",
  longitude: "45",
  datumElevation: "",
  height: "0",
  localTime: "2026-11-13T01:30",
  timeZone: "UTC",
  offset: "",
  mission: "short_lander",
  duration: "24",
  stepSeconds: "300"
};

function finiteNumber(value: string, label: string): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    throw new Error(`${label} must be a finite number.`);
  }
  return parsed;
}

/**
 * Build a validated simulator request payload in the MOON_ME reference frame from resolved UI form values.
 */
function buildRequest(values: FormValues, time: TimeResolution): SimulationRequest {
  if (time.kind !== "resolved") {
    throw new Error("Resolve the local time before submitting the request.");
  }
  const stepSeconds = Number(values.stepSeconds);
  if (!Number.isInteger(stepSeconds)) {
    throw new Error("Sampling step must be a whole number of seconds.");
  }
  const elevationDatumM =
    values.datumElevation.trim() === ""
      ? null
      : finiteNumber(values.datumElevation, "Surface datum elevation");
  const request = {
    coordinate: {
      latitude_deg: finiteNumber(values.latitude, "Latitude"),
      longitude_deg: finiteNumber(values.longitude, "Longitude"),
      elevation_datum_m: elevationDatumM,
      height_m: 0,
      frame: "MOON_ME" as const
    },
    start_time_utc: time.utc,
    mission: {
      id: values.mission,
      duration_hours: finiteNumber(values.duration, "Mission duration")
    },
    configuration: {
      observer_height_m: finiteNumber(values.height, "Observer height"),
      step_seconds: stepSeconds,
      ephemeris_provider: "spice" as const,
      terrain_dataset_id: null
    }
  };
  return assertSimulationRequest<SimulationRequest>(request);
}

function capabilityLabel(available: boolean, label: string): JSX.Element {
  return <li className={available ? "available" : "unavailable"}>{label}: {available ? "available" : "unavailable"}</li>;
}

export default function MissionConfigurationPage() {
  const [values, setValues] = useState<FormValues>(initialValues);
  const [capabilities, setCapabilities] = useState<CapabilityResponse | null>(null);
  const [capabilityError, setCapabilityError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<SubmissionOutcome | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setValues((current) => ({ ...current, timeZone: defaultTimeZone() }));
    void loadCapabilities();
  }, []);

  async function loadCapabilities(): Promise<void> {
    setCapabilityError(null);
    try {
      setCapabilities(await getCapabilities());
    } catch (error) {
      setCapabilityError(error instanceof Error ? error.message : "Capability check failed.");
    }
  }

  const time = useMemo(
    () => resolveLocalTime(values.localTime, values.timeZone, values.offset || undefined),
    [values.localTime, values.offset, values.timeZone]
  );
  const zones = useMemo(() => availableTimeZones(), []);
  const ianaVersion = useMemo(() => bundledIanaVersion(), []);
  const timeZoneOptions = useMemo(
    () => zones.map((zone) => ({ zone, label: timeZoneLabel(zone, values.localTime) })),
    [values.localTime, zones]
  );

  function update<K extends keyof FormValues>(field: K, value: FormValues[K]): void {
    setValues((current) => ({ ...current, [field]: value, ...(field === "localTime" || field === "timeZone" ? { offset: "" } : {}) }));
    setFormError(null);
    setOutcome(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setFormError(null);
    setOutcome(null);
    try {
      const request = buildRequest(values, time);
      setSubmitting(true);
      setOutcome(await submitSimulation(request));
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "The request could not be prepared.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="shell">
      <header className="hero">
        <p className="eyebrow">Aurora · Team Alice in Orbitland · D3-03</p>
        <h1>Mission configuration</h1>
        <p>Configure a reproducible request. This interface does not calculate terrain, SPICE, or mission results in the browser.</p>
        <div style={{ marginTop: "1.25rem", padding: "1rem", borderRadius: "0.5rem", border: "1px solid rgba(6, 182, 212, 0.4)", background: "rgba(6, 182, 212, 0.08)", display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem" }}>
          <div>
            <strong style={{ color: "#38bdf8", display: "block", fontSize: "0.95rem" }}>Aurora Explorer (Gate G8) Now Live</strong>
            <span style={{ fontSize: "0.85rem", opacity: 0.85 }}>Interactive 3D Moon mission analysis, G6 landing-site assessment &amp; G7 rover traversability.</span>
          </div>
          <a href="/explorer" style={{ display: "inline-block", padding: "0.5rem 1rem", background: "#0284c7", color: "#ffffff", borderRadius: "0.375rem", fontWeight: 600, textDecoration: "none", fontSize: "0.85rem" }}>
            Launch Aurora Explorer →
          </a>
        </div>
      </header>

      <section aria-labelledby="capabilities-heading" className="panel">
        <div className="section-heading"><p className="eyebrow">Live service boundary</p><h2 id="capabilities-heading">Capabilities</h2></div>
        {capabilityError ? <div role="alert" className="notice error"><p>{capabilityError}</p><button type="button" onClick={() => void loadCapabilities()}>Retry capability check</button></div> : null}
        {!capabilities && !capabilityError ? <p role="status">Loading simulator capabilities…</p> : null}
        {capabilities ? <><ul className="capabilities">
          {capabilityLabel(capabilities.coordinate_validation, "Coordinate validation")}
          {capabilityLabel(capabilities.utc_validation, "UTC validation")}
          {capabilityLabel(capabilities.spice_ephemeris, "SPICE ephemeris")}
          {capabilityLabel(capabilities.terrain_horizon, "Terrain horizon")}
        </ul><p className="muted">{capabilities.reason}</p></> : null}
      </section>

      <form className="panel form-grid" onSubmit={(event) => void submit(event)}>
        <div className="section-heading"><p className="eyebrow">Contract-backed input</p><h2>Planner request</h2></div>
        <fieldset><legend>Moon_ME coordinate</legend>
          <label>Planetocentric latitude (degrees)<input required type="number" min="-90" max="90" step="any" value={values.latitude} onChange={(event) => update("latitude", event.target.value)} /></label>
          <label>Positive-east longitude (degrees)<input required type="number" min="-180" max="180" step="any" value={values.longitude} onChange={(event) => update("longitude", event.target.value)} /></label>
          <label>Surface datum elevation (metres, optional)<input type="number" step="any" placeholder="0" value={values.datumElevation} onChange={(event) => update("datumElevation", event.target.value)} /></label>
          <label>Observer mast height above surface (metres)<input required type="number" min="0" step="any" value={values.height} onChange={(event) => update("height", event.target.value)} /></label>
          <p className="muted">Frame: <code>MOON_ME</code>. The timezone is a planner preference, not a lunar coordinate property.</p>
        </fieldset>
        <fieldset><legend>Local civil time</legend>
          <label>Local date and time<input required type="datetime-local" value={values.localTime} onChange={(event) => update("localTime", event.target.value)} /></label>
          <label>Planner IANA timezone<input required list="timezone-options" value={values.timeZone} onChange={(event) => update("timeZone", event.target.value)} aria-describedby="timezone-help" /></label>
          <datalist id="timezone-options">{timeZoneOptions.map(({ zone, label }) => <option key={zone} value={zone}>{label}</option>)}</datalist>
          <p id="timezone-help" className="muted">Choose an IANA identifier; abbreviations such as EST are not accepted.</p>
          <p className="muted">Bundled civil-time rules: IANA {ianaVersion}.</p>
          {time.kind === "ambiguous" ? <label>Repeated-time occurrence<select required value={values.offset} onChange={(event) => update("offset", event.target.value)}><option value="">Choose an offset</option>{time.offsets.map((offset) => <option key={offset} value={offset}>{formatUtcOffset(offset)}</option>)}</select></label> : null}
          {time.kind === "nonexistent" ? <p role="alert" className="notice error">This local time does not exist because of a daylight-saving transition. Choose another local time.</p> : null}
          {time.kind === "invalid" ? <p role="alert" className="notice error">{time.message}</p> : null}
          {time.kind === "ambiguous" ? <p role="alert" className="notice warning">This local time occurs twice. Choose which UTC offset you mean.</p> : null}
          {time.kind === "resolved" ? <p className="notice success">Selected local offset: {formatUtcOffset(time.offset)}. Canonical API instant: <code>{time.utc}</code></p> : null}
        </fieldset>
        <fieldset><legend>Mission profile</legend>
          <label>Mission profile<select value={values.mission} onChange={(event) => update("mission", event.target.value as FormValues["mission"])}><option value="solar_rover">Solar rover</option><option value="short_lander">Short lander</option><option value="polar_lander">Polar lander</option><option value="science_resource">Science resource</option></select></label>
          <label>Mission duration (hours)<input required type="number" min="0.000001" max="8760" step="any" value={values.duration} onChange={(event) => update("duration", event.target.value)} /></label>
          <label>Sampling step (whole seconds)<input required type="number" min="1" max="86400" step="1" value={values.stepSeconds} onChange={(event) => update("stepSeconds", event.target.value)} /></label>
        </fieldset>
        {formError ? <p role="alert" className="notice error">{formError}</p> : null}
        <button type="submit" disabled={submitting || time.kind !== "resolved"}>{submitting ? "Submitting…" : "Validate and request simulation"}</button>
      </form>

      {outcome ? <section aria-live="polite" className="panel result"><p className="eyebrow">Simulation response</p>
        {outcome.kind === "unavailable" ? <><h2>Scientific calculation unavailable</h2><p>{outcome.payload.detail.message}</p><p className="muted">No simulation result was calculated. The API confirmed the request coordinate but reports that required scientific dependencies are unavailable.</p></> : null}
        {outcome.kind === "validation" ? <><h2>API validation rejected the request</h2><p>{outcome.message}</p></> : null}
        {outcome.kind === "transport" ? <><h2>Service response unavailable</h2><p>{outcome.message}</p></> : null}
      </section> : null}
    </main>
  );
}

