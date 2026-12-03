import { useEffect, useMemo, useRef, useState } from "react";
import { summarize } from "../state";
import type { TraceFile } from "../types";
import { AgentBadge, TypeBadge } from "./Badges";

interface Props {
  trace: TraceFile;
  visibleIdx: number[];
  index: number;
  onIndex: (i: number) => void;
}

export default function TraceExplorer({ trace, visibleIdx, index, onIndex }: Props) {
  const types = useMemo(() => [...new Set(trace.events.map((e) => e.type))], [trace]);
  const [hidden, setHidden] = useState<Set<string>>(new Set(["observation"]));
  const [agent, setAgent] = useState("all");
  const [query, setQuery] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const roles = Object.fromEntries(trace.meta.agents.map((a) => [a.id, a.role]));

  const rows = visibleIdx.filter((i) => {
    const e = trace.events[i];
    if (hidden.has(e.type)) return false;
    if (agent !== "all" && e.actor !== agent && e.data.message?.recipient !== agent) return false;
    return !query || summarize(e).toLowerCase().includes(query.toLowerCase());
  });

  useEffect(() => {
    listRef.current?.querySelector(`[data-idx="${index}"]`)?.scrollIntoView({ block: "nearest" });
  }, [index]);

  const toggle = (t: string) => setHidden((h) => { const n = new Set(h); if (n.has(t)) n.delete(t); else n.add(t); return n; });

  return (
    <div className="panel flex min-h-0 flex-col p-4">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="panel-title mr-1">Trace explorer</span>
        {types.map((t) => (
          <button key={t} onClick={() => toggle(t)} className={`rounded-full px-2 py-0.5 text-xs ring-1 ${hidden.has(t) ? "text-slate-400 ring-slate-200" : "bg-slate-800 text-white ring-slate-800"}`}>
            {t.replace("_", " ")}
          </button>
        ))}
      </div>
      <div className="mb-2 flex gap-2">
        <select value={agent} onChange={(e) => setAgent(e.target.value)} className="h-8 rounded-lg border border-slate-200 bg-white px-2 text-sm" aria-label="Filter by agent">
          <option value="all">All agents</option>
          {trace.meta.agents.map((a) => <option key={a.id} value={a.id}>{a.id}</option>)}
        </select>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search events…" className="h-8 flex-1 rounded-lg border border-slate-200 px-2 text-sm" />
      </div>
      <div ref={listRef} className="min-h-0 flex-1 overflow-y-auto pr-1">
        {rows.map((i) => {
          const e = trace.events[i];
          return (
            <button key={e.seq} data-idx={i} onClick={() => onIndex(i)}
              className={`flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-sm ${i === index ? "bg-indigo-50 ring-1 ring-indigo-300" : i < index ? "hover:bg-slate-50" : "text-slate-400 hover:bg-slate-50"}`}>
              <span className="mono w-14 shrink-0 text-xs text-slate-400">r{e.round}·{e.seq}</span>
              <AgentBadge id={e.actor} role={roles[e.actor] ?? "system"} />
              <TypeBadge type={e.type} />
              <span className="line-clamp-2">{summarize(e)}</span>
            </button>
          );
        })}
        {!rows.length && <p className="p-4 text-center text-sm text-slate-400">No events match the filters.</p>}
      </div>
    </div>
  );
}
