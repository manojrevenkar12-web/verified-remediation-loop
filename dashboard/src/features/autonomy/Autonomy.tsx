import { motion } from "motion/react";
import { useState } from "react";
import type { Results } from "../../shared/data";
import { weekOf } from "../../shared/data";
import { pct } from "../../shared/format";
import { Section, Segmented } from "../../shared/ui";
import "./autonomy.css";

const SHOWN = [
  { id: "platform", label: "Earned" },
  { id: "platform_static_auto", label: "From day one" },
  { id: "platform_static_approval", label: "Approval forever" },
];

export function Autonomy({ r }: { r: Results }) {
  const [design, setDesign] = useState(r.lead);
  return (
    <Section id="autonomy" title="Autonomy, week by week"
      lede="Every action starts needing a person's approval. Verified outcomes build its record; once the lower bound of its success rate clears the bar, it acts alone. A harmful outcome takes that away again.">
      <Segmented label="Autonomy policy" value={design} options={SHOWN.filter((s) => r.weekly[0]?.[s.id]).map((s) => ({ id: s.id, label: s.label }))} onChange={setDesign} />
      <div className="weeks" role="list" aria-label="Share of incidents resolved by the agent alone, and harmful changes, per week">
        {r.weekly.map((row) => {
          const w = weekOf(row, design);
          return (
            <div key={row.week} role="listitem" className="week"
              aria-label={`Week ${row.week + 1}: ${pct(w.agent_alone, 0)} resolved alone, median recovery ${Math.round(w.mttr_median)} minutes, ${w.harmful_agent} harmful changes`}>
              <div className="week-col" title={`${pct(w.agent_alone, 0)} resolved alone`}>
                <motion.span className="week-fill" initial={false} animate={{ height: `${100 * w.agent_alone}%` }} transition={{ duration: 0.26, ease: [0.4, 0, 0.2, 1] }} />
              </div>
              <span className="week-v">{pct(w.agent_alone, 0)}</span>
              <span className="week-m">{Math.round(w.mttr_median)} min</span>
              <span className={`week-h${w.harmful_agent ? " some" : ""}`}>{w.harmful_agent} harmful</span>
              <span className="week-n">week {row.week + 1}</span>
            </div>
          );
        })}
      </div>
      <p className="weeks-key">Column: incidents resolved by the agent alone. Below: median recovery and harmful changes that week.</p>
      {design === r.lead && r.autoPairs.length > 0 && (
        <p className="pairs">Acting alone at the end: {r.autoPairs.map((p) => <code key={p}>{p}</code>)}</p>
      )}
    </Section>
  );
}
