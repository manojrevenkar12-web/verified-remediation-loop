import type { Results } from "../../shared/data";
import { Section } from "../../shared/ui";
import "./claims.css";

export function Claims({ r }: { r: Results }) {
  return (
    <Section id="claims" title={`Claims locked before the held-out run: ${r.held} of ${r.total} hold${r.split === "heldout" ? "" : " on dev"}`}
      lede="Each claim was locked by hash before the held-out weeks were run once. A claim that fails stays here as failed.">
      <ul className="claims">
        {r.claims.map((c) => (
          <li key={c.id} className={c.holds ? "holds" : "fails"}>
            <span className="claim-mark">{c.holds ? "Holds" : "Fails"}</span>
            <span><span className="mono claim-id">{c.id}</span> {c.text}</span>
          </li>
        ))}
      </ul>
    </Section>
  );
}
