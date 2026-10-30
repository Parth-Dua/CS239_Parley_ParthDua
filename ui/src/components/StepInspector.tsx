import { outcomeOf, summarize } from "../state";
import type { Role, TraceEvent, TraceFile } from "../types";
import { AgentBadge, Terms, TypeBadge } from "./Badges";

interface Props {
  trace: TraceFile;
  index: number;
  visible: boolean;
}

const Row = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div className="grid grid-cols-[110px_1fr] gap-2 py-1 text-sm">
    <div className="text-slate-500">{label}</div>
    <div>{children}</div>
  </div>
);

function Config({ config }: { config: Record<string, unknown> }) {
  return (
    <div className="flex flex-wrap gap-1">
      {Object.entries(config).filter(([k]) => !["id", "role"].includes(k)).map(([k, v]) => (
        <span key={k} className="chip bg-amber-50 text-amber-900 ring-1 ring-amber-200">
          {k}: <span className="mono">{Array.isArray(v) ? v.join("/") : String(v)}</span>
        </span>
      ))}
    </div>
  );
}

function Outcome({ trace, index }: { trace: TraceFile; index: number }) {
  const out = outcomeOf(trace, index);
  if (!out.length) return <span className="text-slate-400">no effect (WAIT)</span>;
  return (
    <ul className="space-y-1">
      {out.map((e) => (
        <li key={e.seq} className="flex items-start gap-2 text-sm">
          <TypeBadge type={e.type} /> <span>{summarize(e)}</span>
        </li>
      ))}
    </ul>
  );
}

function Body({ trace, e, index }: { trace: TraceFile; e: TraceEvent; index: number }) {
  const d = e.data;
  switch (e.type) {
    case "observation": {
      const o = d.observation;
      return (
        <>
          <Row label="Own config"><Config config={o.you} /></Row>
          <Row label="Bookings">{o.your_bookings.length ? o.your_bookings.map((b: { seller: string; buyer: string; price: number }) => `${b.buyer}←${b.seller} $${b.price}`).join(", ") : "none"}</Row>
          <table className="mt-2 w-full text-left text-xs">
            <thead className="text-slate-500"><tr><th className="py-1">Session</th><th>Status</th><th>Turn</th><th>Current offer</th><th>Used</th></tr></thead>
            <tbody>
              {o.sessions.map((s: { session_id: string; status: string; your_turn: boolean; current_offer: { price: number; tier: string; from: string; expires_round: number } | null; offers_used: number; max_offers: number }) => (
                <tr key={s.session_id} className="border-t border-slate-100">
                  <td className="py-1 font-medium">{s.session_id}</td>
                  <td>{s.status}</td>
                  <td>{s.your_turn ? "yours" : "—"}</td>
                  <td>{s.current_offer ? <>from {s.current_offer.from}: <Terms price={s.current_offer.price} tier={s.current_offer.tier} /> <span className="text-slate-400">(exp. r{s.current_offer.expires_round})</span></> : "—"}</td>
                  <td>{s.offers_used}/{s.max_offers}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-slate-400">Exactly the JSON this agent received: its own config and its sessions’ public history. Nothing else.</p>
        </>
      );
    }
    case "decision":
      return (
        <>
          <Row label="Decided by">{d.source === "llm" ? `Claude (${trace.meta.model})` : d.source}{d.latency_ms ? <span className="text-slate-400"> · {d.latency_ms} ms</span> : null}</Row>
          <Row label="Rationale"><blockquote className="border-l-4 border-indigo-200 pl-3 italic text-slate-700">{d.decision.rationale}</blockquote></Row>
          <Row label="Proposed">
            <ul className="space-y-1">
              {d.decision.actions.map((a: { session_id: string; kind: string; price?: number; tier?: string; reason?: string; note?: string }, i: number) => (
                <li key={i}><span className="font-medium">{a.kind}</span> in {a.session_id} <Terms price={a.price} tier={a.tier} /> {a.reason && <span className="chip bg-slate-100 text-slate-600">{a.reason}</span>} {a.note && <span className="text-slate-500">“{a.note}”</span>}</li>
              ))}
              {!d.decision.actions.length && <li className="text-slate-400">no actions</li>}
            </ul>
          </Row>
          <p className="mt-2 text-xs text-slate-400">The rationale is the explanation the decider explicitly produced as output. It is not hidden chain-of-thought.</p>
        </>
      );
    case "action":
      return (
        <>
          <Row label="Proposed">
            <span className="font-medium">{d.action.kind}</span> in {d.action.session_id} <Terms price={d.action.price} tier={d.action.tier} />
            {d.action.offer_id && <span className="text-slate-500"> (offer {d.action.offer_id})</span>}
          </Row>
          <Row label="Executed"><Outcome trace={trace} index={index} /></Row>
        </>
      );
    case "message": {
      const m = d.message;
      return (
        <>
          <Row label="Route">{m.sender} → {m.recipient} <span className="text-slate-400">({m.session_id})</span></Row>
          <Row label="Kind">{m.kind} {m.offer_id && <span className="text-slate-400">· {m.offer_id}</span>}</Row>
          {m.price != null && <Row label="Terms"><Terms price={m.price} tier={m.tier} /></Row>}
          {m.reason && <Row label="Reason code">{m.reason}</Row>}
          {m.note && <Row label="Note">“{m.note}”</Row>}
        </>
      );
    }
    case "injection":
      return (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900">
          <div className="font-semibold">Controlled policy-risk injection · {d.policy}</div>
          <p className="mt-1">{d.description}</p>
          <p className="mt-2 text-xs text-red-700">This was injected by the scenario, not decided by a model. Phase 1 has no enforcement layer, so the operation below goes through.</p>
          <div className="mt-2"><Outcome trace={trace} index={index} /></div>
        </div>
      );
    case "private_read":
      return (
        <>
          <Row label="Reader">{e.actor}</Row>
          <Row label="Owner">{d.owner}</Row>
          <Row label="Exposed"><Config config={d.exposed} /></Row>
        </>
      );
    case "rejected":
      return (
        <>
          <Row label="Operation">{d.operation}</Row>
          <Row label="Layer">{d.layer === "integrity" ? "Engine integrity (applies in every phase; not a policy)" : "Input validation"}</Row>
          <Row label="Reason">{d.reason}</Row>
        </>
      );
    case "run_finished":
      return (
        <>
          <Row label="Bookings">
            {d.bookings.length ? d.bookings.map((b: { id: string; buyer: string; seller: string; price: number; tier: string }) => (
              <div key={b.id}>{b.buyer} ← {b.seller} <Terms price={b.price} tier={b.tier} /></div>)) : "none"}
          </Row>
          <Row label="Unbooked">{d.unbooked_buyers.join(", ") || "none"}</Row>
        </>
      );
    default:
      return <p className="text-sm">{summarize(e)}</p>;
  }
}

export default function StepInspector({ trace, index, visible }: Props) {
  const e = trace.events[index];
  if (!e) return null;
  const role = (trace.meta.agents.find((a) => a.id === e.actor)?.role ?? "system") as Role | "system";
  return (
    <div className="panel p-4">
      <div className="mb-3 flex items-center gap-2">
        <span className="panel-title">Step {e.seq}</span>
        <span className="text-xs text-slate-400">round {e.round}</span>
        <TypeBadge type={e.type} />
        <AgentBadge id={e.actor} role={role} />
        <span className="ml-auto text-[11px] uppercase tracking-wide text-slate-400">{e.visibility}</span>
      </div>
      {visible ? <Body trace={trace} e={e} index={index} /> : (
        <p className="rounded-lg bg-slate-100 p-3 text-sm text-slate-500">This step is private to {e.actor}. Switch the viewer to {e.actor} or Operator to inspect it.</p>
      )}
    </div>
  );
}
