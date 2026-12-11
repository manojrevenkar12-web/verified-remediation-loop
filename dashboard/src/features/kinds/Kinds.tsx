import type { Results } from "../../shared/data";
import { pct } from "../../shared/format";
import { Section } from "../../shared/ui";
import "./kinds.css";

export function Kinds({ r }: { r: Results }) {
  return (
    <Section id="kinds" title="By kind of incident" lede="Where autonomy arrived, and where it did not. Scaling never earned it: the agent mistakes retry storms for capacity problems.">
      <div className="kinds-wrap">
        <table className="kinds">
          <thead><tr><th scope="col">Kind</th><th scope="col">Incidents</th><th scope="col">Median recovery, platform</th><th scope="col">On-call people only</th><th scope="col">Resolved alone</th><th scope="col">Harmful changes</th></tr></thead>
          <tbody>
            {r.kinds.map((k) => (
              <tr key={k.kind}>
                <th scope="row">{k.label}</th><td>{k.n}</td>
                <td className="lead">{k.mttr_median ? `${k.mttr_median} min` : "no impact"}</td>
                <td>{k.people_mttr ? `${k.people_mttr} min` : "no impact"}</td>
                <td><span className="alone" style={{ width: `${Math.max(2, 100 * k.agent_alone)}%` }} />{pct(k.agent_alone, 0)}</td>
                <td className={k.harmful_agent ? "harm" : ""}>{k.harmful_agent}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
