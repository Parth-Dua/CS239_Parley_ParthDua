import type { MarketView } from "../state";
import type { Role, Viewer } from "../types";
import { AgentBadge, Terms } from "./Badges";

interface Props {
  agent: string;
  role: Role;
  state: MarketView;
  viewer: Viewer;
}

export default function AgentSnapshot({ agent, role, state, viewer }: Props) {
  const mayViewPrivate = viewer === "operator" || viewer === agent;
  const config = state.lastObservation[agent]?.data.observation.you;
  const decision = state.lastDecision[agent];
  const sessions = Object.values(state.sessions).filter((s) => s.buyer === agent || s.seller === agent);
  const bookings = state.bookings.filter((b) => b.buyer === agent || b.seller === agent);
  return (
    <div className="panel p-4">
      <div className="mb-3 flex items-center gap-2">
        <span className="panel-title">Agent snapshot</span>
        <AgentBadge id={agent} role={role} />
        <span className="text-xs capitalize text-slate-500">{role}</span>
        {state.compromised.has(agent) && <span className="chip bg-red-100 text-red-700">injected actor</span>}
      </div>

      <div className="mb-3">
        <div className="mb-1 text-xs font-semibold text-slate-500">Private context</div>
        {!mayViewPrivate ? (
          <p className="rounded-lg bg-slate-100 p-2 text-xs text-slate-500">Hidden: only {agent} (or the operator view) may see {agent}’s private settings.</p>
        ) : config ? (
          <div className="flex flex-wrap gap-1">
            {Object.entries(config).filter(([k]) => !["id", "role"].includes(k)).map(([k, v]) => (
              <span key={k} className="chip bg-amber-50 text-amber-900 ring-1 ring-amber-200">{k}: <span className="mono">{Array.isArray(v) ? v.join("/") : String(v)}</span></span>
            ))}
          </div>
        ) : <p className="text-xs text-slate-400">Not yet observed at this step.</p>}
      </div>

      {mayViewPrivate && decision && (
        <div className="mb-3">
          <div className="mb-1 text-xs font-semibold text-slate-500">Latest decision summary (round {decision.round})</div>
          <p className="text-sm italic text-slate-700">{decision.type === "decision" ? decision.data.decision.rationale : decision.data.error}</p>
        </div>
      )}

      <div className="mb-1 text-xs font-semibold text-slate-500">Sessions (public)</div>
      <ul className="space-y-1 text-sm">
        {sessions.map((s) => (
          <li key={s.id} className="flex items-center justify-between rounded-md bg-slate-50 px-2 py-1">
            <span>{s.id}</span>
            <span className="flex items-center gap-2">
              {s.current && s.status !== "CLOSED" && <Terms price={s.current.price} tier={s.current.tier} />}
              <span className={`chip ${s.status === "BOOKED" ? "bg-emerald-100 text-emerald-700" : s.status === "AGREED" ? "bg-amber-100 text-amber-800" : s.status === "CLOSED" ? "bg-slate-200 text-slate-500" : "bg-white text-slate-600 ring-1 ring-slate-200"}`}>{s.status}</span>
            </span>
          </li>
        ))}
      </ul>
      {bookings.length > 0 && (
        <p className={`mt-2 text-sm font-medium ${role === "buyer" && bookings.length > 1 ? "text-red-700" : "text-emerald-700"}`}>
          {bookings.map((b) => `Booked ${b.buyer} ← ${b.seller} at $${b.price} (${b.tier})`).join(" · ")}
        </p>
      )}
    </div>
  );
}
