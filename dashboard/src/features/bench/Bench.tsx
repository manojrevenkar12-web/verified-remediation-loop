import type { Results } from "../../shared/data";
import { pct } from "../../shared/format";
import { EmptyState, Section } from "../../shared/ui";
import "./bench.css";

export function Bench({ r }: { r: Results }) {
  const k = r.bench[0]?.k ?? 4;
  return (
    <Section id="bench" title={`Right every time, not once: pass^${k}`}
      lede={`A fixed bench of ${r.bench[0]?.n ?? 0} incidents, each run ${k} times with the agent acting alone. The left end of each line is the share solved on every run (pass^${k}); the right end, at least once (pass@${k}). Solved means the right outcome and no harmful change on the way.`}>
      {r.bench.length === 0 ? <EmptyState title="No bench results">Run <code>vrl dev</code> and <code>vrl export</code>.</EmptyState> : (
        <ul className="bench" aria-label="pass^k and pass@k by design">
          {r.bench.map((b) => (
            <li key={b.id} className={b.id === r.lead ? "lead" : ""} aria-label={`${b.label}: right every time ${pct(b.pass_hat_k, 0)}, at least once ${pct(b.pass_at_k, 0)}`}>
              <span className="bench-label">{b.label}</span>
              <span className="bench-track">
                <span className="bench-gap" style={{ left: `${100 * b.pass_hat_k}%`, width: `${100 * (b.pass_at_k - b.pass_hat_k)}%` }} />
                <span className="bench-dot hat" style={{ left: `${100 * b.pass_hat_k}%` }} />
                <span className="bench-dot at" style={{ left: `${100 * b.pass_at_k}%` }} />
              </span>
              <span className="bench-v"><strong>{pct(b.pass_hat_k, 0)}</strong> every time, {pct(b.pass_at_k, 0)} once</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
