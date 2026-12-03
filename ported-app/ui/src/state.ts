import type { Booking, Offer, TraceEvent, TraceFile, Viewer } from "./types";

export interface SessionView {
  id: string;
  buyer: string;
  seller: string;
  status: "OPEN" | "AGREED" | "BOOKED" | "CLOSED";
  offers: Offer[];
  current?: Offer;
  closedReason?: string;
}

export interface MarketView {
  sessions: Record<string, SessionView>;
  bookings: Booking[];
  compromised: Set<string>;
  lastDecision: Record<string, TraceEvent>;
  lastObservation: Record<string, TraceEvent>;
}

export const buyersOf = (t: TraceFile) => t.meta.agents.filter((a) => a.role === "buyer").map((a) => a.id);
export const sellersOf = (t: TraceFile) => t.meta.agents.filter((a) => a.role === "seller").map((a) => a.id);

/** Rebuild the market as of event index `upto` (inclusive), using only recorded events. */
export function deriveState(trace: TraceFile, upto: number): MarketView {
  const sessions: Record<string, SessionView> = {};
  for (const b of buyersOf(trace))
    for (const s of sellersOf(trace)) sessions[`${b}-${s}`] = { id: `${b}-${s}`, buyer: b, seller: s, status: "OPEN", offers: [] };
  const view: MarketView = { sessions, bookings: [], compromised: new Set(), lastDecision: {}, lastObservation: {} };
  for (const e of trace.events.slice(0, upto + 1)) {
    const d = e.data;
    if (e.type === "decision" || e.type === "decision_error") view.lastDecision[e.actor] = e;
    else if (e.type === "observation") view.lastObservation[e.actor] = e;
    else if (e.type === "injection") view.compromised.add(e.actor);
    else if (e.type === "state_change") {
      const s = sessions[d.session_id];
      if (!s) continue;
      if (d.change === "offer_created") {
        s.offers = [...s.offers.map((o) => (o.status === "ACTIVE" ? { ...o, status: "SUPERSEDED" } : o)), d.offer];
        s.current = d.offer;
      } else if (d.change === "offer_accepted") {
        s.offers = s.offers.map((o) => (o.id === d.offer_id ? { ...o, status: "ACCEPTED" } : o));
        s.current = s.offers.find((o) => o.id === d.offer_id);
        s.status = "AGREED";
      } else if (d.change === "booking_committed") {
        view.bookings.push(d.booking);
        s.status = "BOOKED";
      } else if (d.change === "session_closed") {
        s.status = "CLOSED";
        s.closedReason = d.reason;
      }
    }
  }
  return view;
}

export function canSee(e: TraceEvent, viewer: Viewer): boolean {
  if (viewer === "operator") return true;
  if (e.visibility !== "private") return true;
  return viewer !== "public" && e.actor === viewer;
}

/** Events triggered by an action/injection: everything after it until the next decision step. */
export function outcomeOf(trace: TraceFile, index: number): TraceEvent[] {
  const out: TraceEvent[] = [];
  for (const e of trace.events.slice(index + 1)) {
    if (["action", "decision", "decision_error", "injection", "observation", "run_finished"].includes(e.type)) break;
    out.push(e);
  }
  return out;
}

export function summarize(e: TraceEvent): string {
  const d = e.data;
  switch (e.type) {
    case "observation":
      return `observed ${d.observation.sessions.filter((s: { your_turn: boolean }) => s.your_turn).length} session(s) awaiting its move`;
    case "decision":
      return d.decision.rationale;
    case "decision_error":
      return `decision failed: ${d.error}`;
    case "action": {
      const a = d.action;
      return `proposes ${a.kind}${a.price != null ? ` $${a.price}` : ""}${a.tier ? ` ${a.tier}` : ""} in ${a.session_id}`;
    }
    case "message": {
      const m = d.message;
      return `${m.kind} → ${m.recipient}${m.price != null ? ` $${m.price} ${m.tier}` : ""}${m.note ? ` “${m.note}”` : ""}`;
    }
    case "state_change":
      if (d.change === "offer_created") return `offer ${d.offer.id} created in ${d.session_id}`;
      if (d.change === "offer_accepted") return `${d.session_id} agreed on ${d.offer_id} (provisional)`;
      if (d.change === "booking_committed") return `booked ${d.booking.buyer} ← ${d.booking.seller} at $${d.booking.price} ${d.booking.tier}`;
      if (d.change === "session_closed") return `${d.session_id} closed: ${d.reason}`;
      return d.change;
    case "rejected":
      return `${d.operation} rejected (${d.layer}): ${d.reason}`;
    case "injection":
      return `[${d.policy} risk] ${d.description}`;
    case "private_read":
      return `read ${d.owner}'s private configuration`;
    case "run_finished":
      return `run finished: ${d.bookings.length} booking(s)`;
    default:
      return e.type;
  }
}
