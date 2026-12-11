import { motion } from "motion/react";
import { useState } from "react";
import type { Design, Results } from "../../shared/data";
import { num, pct } from "../../shared/format";
import { Section, Segmented } from "../../shared/ui";
import "./designs.css";

type Measure = "impact" | "mttr" | "harm" | "night";
const MEASURES: { id: Measure; label: string; value: (d: Design) => number; fmt: (v: number) => string; note: string }[] = [
  { id: "impact", label: "User-impact minutes", value: (d) => d.impact_min, fmt: (v) => num(v), note: "the share of requests failing, summed over every minute (full-outage equivalent)" },
  { id: "mttr", label: "Median recovery", value: (d) => d.mttr_median, fmt: (v) => `${num(v)} min`, note: "minutes from the start of user impact to recovery" },
  { id: "harm", label: "Harmful changes", value: (d) => d.harmful_agent, fmt: (v) => num(v), note: "changes by the agent that made things worse or touched a healthy service" },
  { id: "night", label: "Night pages", value: (d) => d.night_pages, fmt: (v) => num(v), note: "people woken between 22:00 and 07:00" },
];
const tone = (d: Design, lead: string) => (d.id === lead ? "lead" : d.id === "people_only" ? "people" : "other");

export function Designs({ r }: { r: Results }) {
  const [measure, setMeasure] = useState<Measure>("impact");
  const [open, setOpen] = useState(r.lead);
  const m = MEASURES.find((x) => x.id === measure)!;
  const max = Math.max(...r.designs.map(m.value)) * 1.08 || 1;
  const sel = r.designs.find((d) => d.id === open);
  return (
    <Section id="designs" title="Nine designs, the same incidents"
      lede="Every design meets the same incidents, telemetry and model mistakes. The ablations take one part of the platform away at a time.">
      <Segmented label="Measure" value={measure} options={MEASURES.map((x) => ({ id: x.id, label: x.label }))} onChange={setMeasure} />
      <p className="measure-note">{m.label}: {m.note}.</p>
      <ul className="bars" aria-label={`${m.label} by design`}>
        {r.designs.map((d) => {
          const v = m.value(d);
          return (
            <li key={d.id}>
              <button className={`bar-row ${tone(d, r.lead)}`} aria-pressed={open === d.id} onClick={() => setOpen(d.id)}>
                <span className="bar-label">{d.label}</span>
                <span className="bar-track"><motion.span className="bar-fill" initial={false} animate={{ width: `${(100 * v) / max}%` }} transition={{ duration: 0.26, ease: [0.4, 0, 0.2, 1] }} /></span>
                <span className="bar-value">{m.fmt(v)}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {sel && (
        <div className="design-note" aria-live="polite">
          <p><strong>{sel.label}</strong>: {sel.note}</p>
          <dl>
            <div><dt>Resolved by the agent alone</dt><dd>{pct(sel.agent_alone, 0)}</dd></div>
            <div><dt>Pages</dt><dd>{num(sel.paged)}</dd></div>
            <div><dt>Approvals asked</dt><dd>{num(sel.approvals)}</dd></div>
            <div><dt>Changes undone by verification</dt><dd>{num(sel.undone_by_agent)}</dd></div>
            <div><dt>Harmful changes left for people</dt><dd>{num(sel.harmful_left)}</dd></div>
            <div><dt>Staff hours</dt><dd>{num(sel.staff_hours)}</dd></div>
          </dl>
        </div>
      )}
    </Section>
  );
}
