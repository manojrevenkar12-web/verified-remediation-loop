import { useCallback, useEffect, useState } from "react";

/* Shapes of public/data/results.json as `vrl export` writes it. Only the fields the dashboard reads. */
export interface Design {
  id: string; label: string; note: string; incidents: number; mttr_median: number; mttr_p90: number; impact_min: number;
  harmful_agent: number; harmful_left: number; undone_by_agent: number; paged: number; night_pages: number; staff_hours: number;
  agent_alone: number; approvals: number; blocked_dry_run: number; acted_ungrounded: number;
}
export interface WeekStats { n: number; mttr_median: number; agent_alone: number; harmful_agent: number; paged: number }
export interface WeekRow { week: number; autoPools: number; [design: string]: number | WeekStats }
export interface Kind { kind: string; label: string; n: number; mttr_median: number; people_mttr: number; agent_alone: number; harmful_agent: number }
export interface Bench { id: string; label: string; n: number; k: number; pass_at_1: number; pass_at_k: number; pass_hat_k: number }
export interface Event { t: number; who: string; what: string; action?: string; target?: string; reason?: string; tier?: string }
export interface Run { resolved_min: number; harmful: number; paged: boolean; impact_min: number; agent_status: string; trace: Event[] }
export interface Example { id: string; kind: string; night: boolean; symptom: string; root: string; coincident: string | null; right: [string, string];
  platform?: Run; naive_autonomous?: Run; people_only?: Run }
export interface Claim { id: string; text: string; holds: boolean }
export interface Results {
  split: string; weeks: number; lead: string; designs: Design[]; weekly: WeekRow[]; kinds: Kind[]; bench: Bench[];
  examples: Record<string, Example>; autoPairs: string[]; claims: Claim[]; held: number; total: number;
  derived: { impact_cut_vs_people: number; mttr_cut_vs_people: number; night_page_cut_vs_people: number; alone_first_weeks: number; alone_last_weeks: number };
}

export type Load<T> = { state: "loading" } | { state: "error"; message: string } | { state: "empty" } | { state: "ready"; data: T };

export function useJson<T>(path: string, isEmpty: (d: T) => boolean = () => false): Load<T> & { retry: () => void } {
  const [load, setLoad] = useState<Load<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);
  useEffect(() => {
    let live = true;
    setLoad({ state: "loading" });
    fetch(path)
      .then(async (r) => {
        if (r.status === 404) { if (live) setLoad({ state: "empty" }); return; }
        if (!r.ok) throw new Error(`${path} answered HTTP ${r.status}`);
        const data = (await r.json()) as T;
        if (live) setLoad(isEmpty(data) ? { state: "empty" } : { state: "ready", data });
      })
      .catch((e: Error) => { if (live) setLoad({ state: "error", message: e.message }); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, attempt]);
  return { ...load, retry } as Load<T> & { retry: () => void };
}

export const weekOf = (row: WeekRow, design: string) => row[design] as WeekStats;
export const byId = (r: Results, id: string) => r.designs.find((d) => d.id === id)!;
