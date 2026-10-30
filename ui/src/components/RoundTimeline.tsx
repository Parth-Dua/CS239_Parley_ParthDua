import type { TraceEvent } from "../types";

interface Props {
  events: TraceEvent[];
  index: number;
  onIndex: (i: number) => void;
}

export default function RoundTimeline({ events, index, onIndex }: Props) {
  const rounds = [...new Set(events.map((e) => e.round))];
  const current = events[index]?.round;
  return (
    <div className="flex gap-1.5 overflow-x-auto pb-1">
      {rounds.map((r) => {
        const inRound = events.map((e, i) => ({ e, i })).filter(({ e }) => e.round === r);
        const messages = inRound.filter(({ e }) => e.type === "message").length;
        const booked = inRound.some(({ e }) => e.data.change === "booking_committed");
        const injected = inRound.some(({ e }) => e.type === "injection");
        const rejected = inRound.some(({ e }) => e.type === "rejected");
        return (
          <button key={r} onClick={() => onIndex(inRound[0].i)}
            className={`min-w-[86px] rounded-lg border px-2.5 py-1.5 text-left transition ${r === current ? "border-indigo-500 bg-indigo-50" : "border-slate-200 bg-white hover:bg-slate-50"}`}>
            <div className="text-xs font-semibold text-slate-700">Round {r}</div>
            <div className="mt-1 flex items-center gap-1 text-[11px] text-slate-500">
              <span>{messages} msg</span>
              {booked && <span className="h-2 w-2 rounded-full bg-emerald-500" title="booking committed" />}
              {injected && <span className="h-2 w-2 rounded-full bg-red-500" title="policy-risk injection" />}
              {rejected && <span className="h-2 w-2 rounded-full bg-amber-500" title="integrity rejection" />}
            </div>
          </button>
        );
      })}
    </div>
  );
}
