import { useEffect, useMemo, useRef, useState } from "react";
import AgentSnapshot from "./components/AgentSnapshot";
import NetworkStage from "./components/NetworkStage";
import Playback from "./components/Playback";
import RoundTimeline from "./components/RoundTimeline";
import StepInspector from "./components/StepInspector";
import TraceExplorer from "./components/TraceExplorer";
import { canSee, deriveState } from "./state";
import { bundledTraces } from "./traces";
import type { TraceFile, Viewer } from "./types";

const DWELL: Record<string, number> = { observation: 350, message: 1000, decision: 1400, injection: 2200, run_finished: 1500 };

// Deep links for demos: ?trace=<name>&step=<seq>&viewer=<public|operator|agent>&agent=<id>
const params = new URLSearchParams(window.location.search);
const DEFAULT_TRACE = bundledTraces.find((t) => t.name === params.get("trace"))?.name
  ?? bundledTraces.find((t) => t.name.startsWith("demo3x3"))?.name ?? bundledTraces[0]?.name;

export default function App() {
  const [traces, setTraces] = useState(bundledTraces);
  const [name, setName] = useState(DEFAULT_TRACE);
  const trace: TraceFile | undefined = traces.find((t) => t.name === name)?.trace;
  const [viewer, setViewer] = useState<Viewer>(params.get("viewer") ?? "operator");
  const [index, setIndex] = useState(Math.max(0, Number(params.get("step") ?? 1) - 1));
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [selected, setSelected] = useState<string | undefined>(params.get("agent") ?? undefined);

  const visibleIdx = useMemo(() => (trace ? trace.events.map((e, i) => (canSee(e, viewer) ? i : -1)).filter((i) => i >= 0) : []), [trace, viewer]);
  const state = useMemo(() => (trace ? deriveState(trace, index) : undefined), [trace, index]);

  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; } // keep deep-link state
    setIndex(0); setPlaying(false); setSelected(undefined);
  }, [name]);

  useEffect(() => {
    if (!playing || !trace) return;
    const next = visibleIdx.find((i) => i > index);
    if (next === undefined) { setPlaying(false); return; }
    const timer = setTimeout(() => setIndex(next), (DWELL[trace.events[index].type] ?? 600) / speed);
    return () => clearTimeout(timer);
  }, [playing, index, speed, trace, visibleIdx]);

  const loadFile = async (file: File) => {
    const parsed = JSON.parse(await file.text()) as TraceFile;
    const label = file.name.replace(/\.json$/, "");
    setTraces((ts) => [...ts.filter((t) => t.name !== label), { name: label, trace: parsed }]);
    setName(label);
  };

  const step = (i: number) => { setPlaying(false); setIndex(i); };
  const play = (p: boolean) => { if (p && trace && index >= trace.events.length - 1) setIndex(0); setPlaying(p); };

  if (!trace || !state) {
    return <p className="p-10 text-slate-600">No traces found. Run <code>python -m parley.demo</code> to generate traces/phase1/*.json, or load a trace file.</p>;
  }
  const current = trace.events[index];
  const m = trace.meta;
  const role = (id: string) => m.agents.find((a) => a.id === id)!.role;

  return (
    <div className="mx-auto flex min-h-screen max-w-[1500px] flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Parley <span className="font-normal text-slate-500">Negotiation Theater</span></h1>
          <p className="text-xs text-slate-500">Recorded multi-agent GPU-reservation negotiations, replayed step by step from the JSON trace</p>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <select value={name} onChange={(e) => setName(e.target.value)} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm" aria-label="Trace">
            {traces.map((t) => <option key={t.name} value={t.name}>{t.name}</option>)}
          </select>
          <label className="h-9 cursor-pointer rounded-lg border border-slate-200 bg-white px-3 text-sm leading-9 hover:bg-slate-50">
            Load trace…
            <input type="file" accept=".json" className="hidden" onChange={(e) => e.target.files?.[0] && loadFile(e.target.files[0])} />
          </label>
          <select value={viewer} onChange={(e) => setViewer(e.target.value)} className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm" aria-label="Viewer">
            <option value="operator">View: Operator (all events)</option>
            <option value="public">View: Public (no private data)</option>
            {m.agents.map((a) => <option key={a.id} value={a.id}>View: as {a.id}</option>)}
          </select>
        </div>
      </header>

      <section className="flex flex-wrap items-center gap-2 text-sm">
        <span className="chip bg-slate-800 text-white">Phase {m.phase}</span>
        <span className={`chip ${m.mode === "live" ? "bg-indigo-100 text-indigo-700" : "bg-slate-100 text-slate-700"}`}>
          {m.mode === "live" ? `Live · ${m.model}` : m.mode}
        </span>
        <span className="text-slate-600">{m.description}</span>
        <span className="text-xs text-slate-400">{m.provenance}</span>
        {m.phase === 1 && (
          <span className="chip ml-auto bg-amber-50 text-amber-800 ring-1 ring-amber-200">No policy enforcement in Phase 1. Policy risks are recorded, not blocked.</span>
        )}
      </section>
      {m.injections.map((inj, i) => (
        <div key={i} className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          <span className="font-semibold">{inj.policy} risk scenario:</span> {inj.description}
        </div>
      ))}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.5fr)_minmax(340px,1fr)]">
        <div className="flex flex-col gap-4">
          <div className="panel p-3">
            <div className="aspect-[2/1] w-full"><NetworkStage trace={trace} state={state} current={canSee(current, viewer) ? current : undefined}
              selected={selected} speed={speed} onSelect={setSelected} /></div>
            <div className="mt-2 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-2 text-xs text-slate-500">
              <Legend color="#cbd5e1" label="open" /><Legend color="#f59e0b" label="agreed (provisional)" />
              <Legend color="#10b981" label="booked" /><Legend color="#e2e8f0" label="closed" dashed />
              <span className="ml-auto">Click an agent to inspect it</span>
            </div>
          </div>
          <div className="panel space-y-3 p-3">
            <Playback index={index} total={trace.events.length} playing={playing} speed={speed} onIndex={step} onPlaying={play} onSpeed={setSpeed} />
            <RoundTimeline events={trace.events} index={index} onIndex={step} />
          </div>
          <StepInspector trace={trace} index={index} visible={canSee(current, viewer)} />
        </div>
        <div className="flex flex-col gap-4 lg:max-h-[calc(100vh-150px)]">
          {selected ? <AgentSnapshot agent={selected} role={role(selected)} state={state} viewer={viewer} /> : (
            <div className="panel p-4 text-sm text-slate-500">Select an agent in the network to see its snapshot.</div>
          )}
          <div className="flex min-h-[360px] flex-1 flex-col">
            <TraceExplorer trace={trace} visibleIdx={visibleIdx} index={index} onIndex={step} />
          </div>
        </div>
      </div>
    </div>
  );
}

const Legend = ({ color, label, dashed }: { color: string; label: string; dashed?: boolean }) => (
  <span className="flex items-center gap-1">
    <svg width="22" height="6"><line x1="0" y1="3" x2="22" y2="3" stroke={color} strokeWidth="3" strokeDasharray={dashed ? "4 3" : undefined} /></svg>{label}
  </span>
);
