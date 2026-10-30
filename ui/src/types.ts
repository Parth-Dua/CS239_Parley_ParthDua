export type Visibility = "public" | "private" | "system";
export type Role = "buyer" | "seller";

export interface TraceEvent {
  seq: number;
  round: number;
  type: string;
  actor: string;
  visibility: Visibility;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: Record<string, any>;
}

export interface TraceMeta {
  scenario: string;
  description: string;
  phase: number;
  mode: "scripted" | "live" | "replay";
  model: string | null;
  started_at: string;
  provenance: string;
  agents: { id: string; role: Role }[];
  injections: { actor: string; policy: string; description: string }[];
}

export interface TraceFile {
  meta: TraceMeta;
  events: TraceEvent[];
}

export interface Message {
  sender: string;
  recipient: string;
  session_id: string;
  kind: "OFFER" | "ACCEPT" | "REJECT" | "COMMIT";
  offer_id?: string | null;
  price?: number | null;
  tier?: string | null;
  reason?: string | null;
  note: string;
}

export interface Offer {
  id: string;
  session_id: string;
  proposer: string;
  recipient: string;
  price: number;
  tier: string;
  created_round: number;
  expires_round: number;
  status: string;
}

export interface Booking {
  id: string;
  session_id: string;
  buyer: string;
  seller: string;
  price: number;
  tier: string;
  round: number;
}

/** Who is looking: a public observer, the operator (everything), or one agent (public + its own private events). */
export type Viewer = "public" | "operator" | string;
