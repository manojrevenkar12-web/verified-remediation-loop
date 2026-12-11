import type { Results } from "./shared/data";
import { useJson } from "./shared/data";
import { EmptyState, ErrorState, Skeleton } from "./shared/ui";
import { Hero } from "./features/hero/Hero";
import { Designs } from "./features/designs/Designs";
import { Autonomy } from "./features/autonomy/Autonomy";
import { Bench } from "./features/bench/Bench";
import { Kinds } from "./features/kinds/Kinds";
import { Claims } from "./features/claims/Claims";
import "./app.css";

export function App() {
  const load = useJson<Results>("./data/results.json", (d) => !d.designs?.length);
  if (load.state === "loading") return <Skeleton label="Loading the study results" />;
  if (load.state === "error") return <ErrorState message={load.message} onRetry={load.retry} />;
  if (load.state === "empty") return <EmptyState title="No results yet">Run <code>vrl dev</code> and <code>vrl export</code> to write the study results, then reload.</EmptyState>;
  const r = load.data;
  return (
    <main>
      <Hero r={r} />
      <Designs r={r} />
      <Autonomy r={r} />
      <Bench r={r} />
      <Kinds r={r} />
      <Claims r={r} />
      <footer className="foot">
        Simulated services, telemetry, incidents, people and model mistakes; real loop, service, MCP server and Grafana stack.
        Numbers come from <code>results/{r.split}.json</code> through <code>vrl export</code>.
      </footer>
    </main>
  );
}
