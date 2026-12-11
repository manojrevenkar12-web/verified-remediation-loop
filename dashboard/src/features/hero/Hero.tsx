import { useState } from "react";
import type { Results } from "../../shared/data";
import { byId } from "../../shared/data";
import { num, pct } from "../../shared/format";
import { Segmented } from "../../shared/ui";
import { Lane } from "./Timeline";
import "./hero.css";

const KINDS: { id: string; label: string; why: string }[] = [
  { id: "bad_deploy", label: "Bad deploy", why: "Two services deployed minutes before the alert. The agent picks the wrong one first; verification sees no recovery, undoes it and rolls back the right one." },
  { id: "downstream", label: "Failing dependency", why: "The errors show on the caller, the cause is the service it calls. Following the failing span finds it." },
  { id: "retry_storm", label: "Retry storm", why: "It looks like a capacity problem. Scaling makes it worse; the telemetry shows it within minutes." },
  { id: "memory_leak", label: "Memory leak", why: "A restart clears the symptom for a while. The watch window sees it come back and rolls back the deploy." },
  { id: "noisy_alert", label: "Noisy alert", why: "A latency blip with no user impact. The right move is to change nothing and say why." },
  { id: "provider_outage", label: "Provider outage", why: "The payment provider is down. Nothing inside the system fixes it: escalate quickly." },
];

export function Hero({ r }: { r: Results }) {
  const available = KINDS.filter((k) => r.examples[k.id]);
  const [kind, setKind] = useState(available[0]?.id ?? "bad_deploy");
  const ex = r.examples[kind];
  const L = byId(r, r.lead);
  const P = byId(r, "people_only");
  const scale = ex ? Math.max(30, ...["platform", "naive_autonomous", "people_only"].map((k) => (ex[k as "platform"]?.resolved_min ?? 0) + 4)) : 60;
  return (
    <header className="hero">
      <div className="hero-copy">
        <p className="hero-kicker">verified-remediation-loop</p>
        <h1>An agent may change production only when the telemetry says it is safe, and only after it has earned it.</h1>
        <p className="hero-body">
          Every change is dry-run against the target's own telemetry, verified against it a few minutes later and undone if the symptom
          did not recover. Each kind of action earns the right to run without a person from its verified record.
        </p>
        <dl className="hero-facts">
          <div><dt>User-impact minutes vs on-call people alone</dt><dd>{num(L.impact_min)} <span>vs {num(P.impact_min)}</span></dd></div>
          <div><dt>Night pages</dt><dd>{L.night_pages} <span>vs {P.night_pages}</span></dd></div>
          <div><dt>Harmful changes left for people to find</dt><dd>{L.harmful_left}</dd></div>
          <div><dt>Resolved alone, first two weeks then last four</dt><dd>{pct(r.derived.alone_first_weeks, 0)} <span>then {pct(r.derived.alone_last_weeks, 0)}</span></dd></div>
        </dl>
      </div>
      {ex && (
        <section className="hero-case" aria-labelledby="case-h">
          <h2 id="case-h" className="case-title">One incident, three ways</h2>
          <Segmented label="Kind of incident" value={kind} options={available.map((k) => ({ id: k.id, label: k.label }))} onChange={setKind} />
          <p className="case-why">{KINDS.find((k) => k.id === kind)!.why} <span className="mono">{ex.id}{ex.night ? ", at night" : ""}</span></p>
          <div className="axis" aria-hidden="true"><span>0</span><span>{Math.round(scale / 2)} min</span><span>{scale} min</span></div>
          {ex.platform && <Lane key={`${kind}-p`} label="Platform" run={ex.platform} scale={scale} play tone="lead" />}
          {ex.naive_autonomous && <Lane key={`${kind}-n`} label="Agent, first idea, no checks" run={ex.naive_autonomous} scale={scale} play tone="other" />}
          {ex.people_only && <Lane key={`${kind}-o`} label="On-call people only" run={ex.people_only} scale={scale} play tone="people" />}
        </section>
      )}
    </header>
  );
}
