"use client";

import { useId, useRef, type FormEvent } from "react";
import { useExplorer } from "@/lib/explorer/context";
import { MISSION_TYPE_PRESETS } from "@/lib/explorer/data";
import { formatMissionDraft, missionFieldKeys, missionFields } from "@/lib/explorer/mission-requirements";
import styles from "./workspace.module.css";

export function MissionTemplate() {
  const { state, requirements } = useExplorer();
  const template = MISSION_TYPE_PRESETS.find(item => item.id === state.missionType);
  if (!template) return null;
  const proposed = formatMissionDraft({ ...state.constraints, ...template.recommendedConstraints });
  const applied = formatMissionDraft(state.constraints);

  return (
    <section className={styles.requirements} aria-label="Mission category recommendations">
      <details>
        <summary>Preview recommended requirements</summary>
        <dl>
          {missionFieldKeys.map(key => (
            <div key={key}>
              <dt>{missionFields[key].label}</dt>
              <dd>{applied[key]} {missionFields[key].unit}
                {applied[key] !== proposed[key] && <> → {proposed[key]} {missionFields[key].unit}</>}
              </dd>
            </div>
          ))}
        </dl>
      </details>
      <p>Choosing a category preserves applied requirements. Applying its recommendations replaces current edits and preserves applied coverage thresholds.</p>
      <button type="button" onClick={requirements.applyTemplate}>Apply selected category’s recommended constraints</button>
    </section>
  );
}

export function MissionRequirements({ onReview }: { onReview?: (trigger: HTMLButtonElement) => void } = {}) {
  const { requirements, isG6Selected, g6 } = useExplorer();
  const prefix = useId();
  const form = useRef<HTMLFormElement>(null);

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const invalid = requirements.apply();
    if (invalid) form.current?.querySelector<HTMLInputElement>(`[name="${invalid}"]`)?.focus();
  }

  return (
    <form ref={form} className={styles.requirements} onSubmit={apply} aria-label="G6 mission requirements">
      <p>These requirements are used when you run a G6 synthetic assessment.</p>
      {missionFieldKeys.map(key => {
        const field = missionFields[key];
        const id = `${prefix}-${key}`;
        const error = requirements.errors[key];
        return (
          <div className={styles.requirementField} key={key}>
            <label htmlFor={id}>{field.label} ({field.unit})</label>
            <input
              id={id}
              name={key}
              type="text"
              inputMode="decimal"
              autoComplete="off"
              maxLength={64}
              value={requirements.draft[key]}
              onChange={event => requirements.edit(key, event.target.value)}
              aria-invalid={Boolean(error)}
              aria-describedby={error ? `${id}-description ${id}-error` : `${id}-description`}
            />
            <small id={`${id}-description`}>{field.description}</small>
            {error && <p id={`${id}-error`} role="alert">{error}</p>}
          </div>
        );
      })}
      <p role="status">{requirements.dirty ? "Unapplied requirements" : "Requirements applied"}</p>
      <div className={styles.requirementActions}>
        <button type="submit">Apply requirements</button>
        <button type="button" disabled={!requirements.dirty} onClick={requirements.discard}>Discard edits</button>
        <button type="button" onClick={requirements.reset}>Reset requirements</button>
        {onReview && isG6Selected && g6.request && !requirements.dirty && (
          <button type="button" onClick={event => onReview(event.currentTarget)}>Continue to assessment</button>
        )}
      </div>
      <details>
        <summary>Unavailable for G6</summary>
        <p>Continuous sunlight, Earth visibility, communication outages, observer height, footprint edits, analysis start/end and sampling, and rover parameters require backend support. G6 uses a fixed server-owned footprint and evidence timestamp.</p>
      </details>
    </form>
  );
}
