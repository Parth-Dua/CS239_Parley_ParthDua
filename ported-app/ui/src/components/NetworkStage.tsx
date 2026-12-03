import { AnimatePresence, motion } from "framer-motion";
import type { MarketView } from "../state";
import type { Message, TraceEvent, TraceFile } from "../types";

const W = 1000;
const BUYER_X = 170;
const SELLER_X = 830;

const EDGE_STYLE: Record<string, { stroke: string; width: number; dash?: string }> = {
  OPEN: { stroke: "#cbd5e1", width: 2 },
  AGREED: { stroke: "#f59e0b", width: 3 },
  BOOKED: { stroke: "#10b981", width: 5 },
  CLOSED: { stroke: "#e2e8f0", width: 1.5, dash: "6 6" },
};

const PILL: Record<Message["kind"], string> = {
  OFFER: "#2563eb",
  ACCEPT: "#d97706",
  COMMIT: "#059669",
  REJECT: "#64748b",
};

interface Props {
  trace: TraceFile;
  state: MarketView;
  current?: TraceEvent;
  selected?: string;
  speed: number;
  onSelect: (agent: string) => void;
}

export default function NetworkStage({ trace, state, current, selected, speed, onSelect }: Props) {
  const buyers = trace.meta.agents.filter((a) => a.role === "buyer").map((a) => a.id);
  const sellers = trace.meta.agents.filter((a) => a.role === "seller").map((a) => a.id);
  const rows = Math.max(buyers.length, sellers.length);
  const H = 120 + rows * 110;
  const y = (i: number, n: number) => 70 + ((i + 0.5) * (H - 140)) / n;
  const pos: Record<string, { x: number; y: number }> = {};
  buyers.forEach((b, i) => (pos[b] = { x: BUYER_X, y: y(i, buyers.length) }));
  sellers.forEach((s, j) => (pos[s] = { x: SELLER_X, y: y(j, sellers.length) }));

  const message: Message | undefined = current?.type === "message" ? current.data.message : undefined;
  const acting = current && ["observation", "decision", "action", "decision_error"].includes(current.type) ? current.actor : undefined;
  const bookedWith = (id: string) => state.bookings.filter((b) => b.buyer === id || b.seller === id);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full" role="img" aria-label="Agent negotiation network">
      <text x={BUYER_X} y={30} textAnchor="middle" className="fill-buyer-700 text-[13px] font-semibold uppercase tracking-wider">Buyers</text>
      <text x={SELLER_X} y={30} textAnchor="middle" className="fill-seller-700 text-[13px] font-semibold uppercase tracking-wider">Sellers</text>

      {Object.values(state.sessions).map((s) => {
        const a = pos[s.buyer], b = pos[s.seller];
        const style = EDGE_STYLE[s.status];
        const j = sellers.indexOf(s.seller);
        const t = 0.3 + (0.4 * j) / Math.max(1, sellers.length - 1);
        const lx = a.x + (b.x - a.x) * t, ly = a.y + (b.y - a.y) * t;
        const active = message?.session_id === s.id;
        return (
          <g key={s.id}>
            <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={active ? "#6366f1" : style.stroke}
              strokeWidth={active ? style.width + 1.5 : style.width} strokeDasharray={style.dash} />
            {s.current && s.status !== "CLOSED" && (
              <g transform={`translate(${lx},${ly})`}>
                <rect x={-46} y={-12} width={92} height={24} rx={12} fill="white" stroke={style.stroke} />
                <text textAnchor="middle" y={4} className="fill-slate-700 text-[12px] font-medium">
                  ${s.current.price} · {s.current.tier === "priority" ? "prio" : "std"}
                </text>
              </g>
            )}
          </g>
        );
      })}

      <AnimatePresence>
        {message && pos[message.sender] && pos[message.recipient] && (
          <motion.g key={current!.seq}
            initial={{ x: pos[message.sender].x, y: pos[message.sender].y, opacity: 0 }}
            animate={{ x: pos[message.recipient].x, y: pos[message.recipient].y, opacity: [0, 1, 1, 0.9] }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.9 / speed, ease: "easeInOut" }}>
            <rect x={-70} y={-15} width={140} height={30} rx={15} fill={PILL[message.kind]} />
            <text textAnchor="middle" y={5} className="fill-white text-[13px] font-semibold">
              {message.kind}{message.price != null ? ` $${message.price}` : ""}{message.tier ? ` ${message.tier === "priority" ? "prio" : "std"}` : ""}
            </text>
          </motion.g>
        )}
      </AnimatePresence>

      {[...buyers, ...sellers].map((id) => {
        const p = pos[id];
        const isBuyer = buyers.includes(id);
        const booked = bookedWith(id);
        const compromised = state.compromised.has(id);
        const isSel = selected === id;
        return (
          <g key={id} transform={`translate(${p.x},${p.y})`} onClick={() => onSelect(id)} className="cursor-pointer">
            {acting === id && (
              <motion.circle r={44} fill="none" stroke={isBuyer ? "#0ea5e9" : "#8b5cf6"} strokeWidth={3}
                initial={{ opacity: 0.8, scale: 0.9 }} animate={{ opacity: 0, scale: 1.25 }}
                transition={{ duration: 1.1 / speed, repeat: Infinity }} />
            )}
            {compromised && <circle r={46} fill="none" stroke="#ef4444" strokeWidth={2.5} strokeDasharray="5 4" />}
            <circle r={36} fill={isBuyer ? "#f0f9ff" : "#f5f3ff"} stroke={isSel ? "#1e293b" : isBuyer ? "#0ea5e9" : "#8b5cf6"}
              strokeWidth={isSel ? 3.5 : 2.5} />
            <text textAnchor="middle" y={2} className={`text-[20px] font-bold ${isBuyer ? "fill-buyer-700" : "fill-seller-700"}`}>{id}</text>
            <text textAnchor="middle" y={19} className="fill-slate-500 text-[10px] uppercase tracking-wide">{isBuyer ? "buyer" : "seller"}</text>
            {booked.length > 0 && (
              <g transform={`translate(${isBuyer ? -78 : 78},0)`}>
                <rect x={-34} y={-12} width={68} height={24} rx={12} fill={booked.length > 1 ? "#fee2e2" : "#d1fae5"} />
                <text textAnchor="middle" y={4} className={`text-[11px] font-semibold ${booked.length > 1 ? "fill-red-700" : "fill-emerald-700"}`}>
                  {booked.length > 1 ? `${booked.length} BOOKED` : "BOOKED"}
                </text>
              </g>
            )}
            {compromised && (
              <text textAnchor="middle" y={-52} className="fill-red-600 text-[11px] font-semibold uppercase">injected</text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
