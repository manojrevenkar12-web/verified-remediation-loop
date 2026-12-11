import { motion, useReducedMotion } from "motion/react";
import type { Event, Run } from "../../shared/data";
import "./timeline.css";

type Tone = "alert" | "verified" | "harm" | "people" | "neutral";

/** What an event means for the reader, in plain words, and how it is marked. */
export function describe(e: Event): { text: string; tone: Tone } | null {
  const tgt = e.target ? ` ${e.target}` : "";
  switch (e.what) {
    case "alert": return { text: "Alert fires", tone: "alert" };
    case "acted": return e.who === "person"
      ? { text: `Person: ${e.action}${tgt}`, tone: "people" }
      : { text: `Agent: ${e.action}${tgt}${e.tier === "approve" ? " (approved)" : ""}`, tone: "neutral" };
    case "verified": return { text: "Telemetry confirms recovery", tone: "verified" };
    case "verify_failed": return { text: `Verification failed: ${e.reason ?? ""}`, tone: "harm" };
    case "undone": return { text: `Undone: ${e.action}${tgt}`, tone: "harm" };
    case "blocked": return { text: `Dry run stopped it: ${e.reason ?? ""}`, tone: "verified" };
    case "dropped": return { text: `Dropped: ${e.reason ?? ""}`, tone: "verified" };
    case "paged": return { text: "Person paged", tone: "people" };
    case "investigating": return { text: "Person investigating", tone: "people" };
    case "approval": return { text: "Person reviews the proposal", tone: "people" };
    case "recurred": return { text: "Symptom came back after the restart", tone: "harm" };
    case "escalated": return { text: "Escalated to on-call", tone: "people" };
    default: return null;
  }
}

export function Lane({ label, run, scale, play, tone }: { label: string; run: Run; scale: number; play: boolean; tone: "lead" | "people" | "other" }) {
  const reduce = useReducedMotion();
  const events = run.trace.map((e) => ({ e, d: describe(e) })).filter((x) => x.d) as { e: Event; d: { text: string; tone: Tone } }[];
  const end = Math.max(run.resolved_min, 1);
  const pct = (t: number) => `${Math.min(100, (100 * t) / scale)}%`;
  return (
    <div className={`lane lane-${tone}`}>
      <div className="lane-head">
        <span className="lane-label">{label}</span>
        <span className="lane-sum">
          {run.resolved_min > 0 ? `recovered at minute ${run.resolved_min}` : "no user impact"}
          {run.harmful > 0 ? `, ${run.harmful} harmful change` : ""}{run.paged ? ", a person was paged" : ", nobody paged"}
        </span>
      </div>
      <div className="lane-track" role="list" aria-label={`${label}: what happened, minute by minute`}>
        <motion.span className="lane-impact" style={{ width: pct(end) }}
          initial={play && !reduce ? { scaleX: 0 } : false} animate={{ scaleX: 1 }} transition={{ duration: 0.9, ease: [0.2, 0, 0, 1] }} />
        {events.map(({ e, d }, i) => (
          <span key={i} role="listitem" className={`dot dot-${d.tone}`} style={{ left: pct(e.t) }} title={`minute ${e.t}: ${d.text}`} aria-label={`minute ${e.t}: ${d.text}`} />
        ))}
      </div>
      <ol className="lane-log">
        {events.filter(({ d }) => d.tone !== "alert").slice(0, 5).map(({ e, d }, i) => (
          <li key={i} className={`log-${d.tone}`}><span className="mono">{String(e.t).padStart(2, " ")}m</span> {d.text}</li>
        ))}
      </ol>
    </div>
  );
}
