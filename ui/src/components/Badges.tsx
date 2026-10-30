import type { Role } from "../types";

export const AgentBadge = ({ id, role }: { id: string; role?: Role | "system" }) => (
  <span className={`chip ${role === "buyer" ? "bg-buyer-100 text-buyer-700" : role === "seller" ? "bg-seller-100 text-seller-700" : "bg-slate-100 text-slate-600"}`}>
    {id}
  </span>
);

const TYPE_STYLE: Record<string, string> = {
  observation: "bg-slate-100 text-slate-600",
  decision: "bg-indigo-100 text-indigo-700",
  decision_error: "bg-red-100 text-red-700",
  action: "bg-sky-100 text-sky-700",
  message: "bg-blue-100 text-blue-700",
  state_change: "bg-emerald-100 text-emerald-700",
  rejected: "bg-amber-100 text-amber-800",
  injection: "bg-red-100 text-red-700",
  private_read: "bg-rose-100 text-rose-700",
  run_finished: "bg-slate-200 text-slate-700",
};

export const TypeBadge = ({ type }: { type: string }) => (
  <span className={`chip ${TYPE_STYLE[type] ?? "bg-slate-100 text-slate-600"}`}>{type.replace("_", " ")}</span>
);

export const Terms = ({ price, tier }: { price?: number | null; tier?: string | null }) =>
  price != null ? <span className="mono font-semibold">${price} <span className="font-normal text-slate-500">{tier}</span></span> : null;
