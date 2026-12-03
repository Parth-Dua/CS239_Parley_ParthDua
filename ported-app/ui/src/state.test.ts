import { describe, expect, it } from "vitest";
import { canSee, deriveState, outcomeOf } from "./state";
import { bundledTraces } from "./traces";

describe("deriveState", () => {
  it.each(bundledTraces.map((t) => [t.name, t.trace] as const))("rebuilds final bookings of %s from events alone", (_, trace) => {
    const last = trace.events.length - 1;
    const view = deriveState(trace, last);
    const recorded = trace.events[last].data.bookings;
    expect(view.bookings.map((b) => b.id)).toEqual(recorded.map((b: { id: string }) => b.id));
    for (const [id, s] of Object.entries(trace.events[last].data.sessions as Record<string, { status: string }>))
      expect(view.sessions[id].status).toBe(s.status);
  });

  it("starts with every session open and no bookings", () => {
    const { trace } = bundledTraces[0];
    const view = deriveState(trace, -1);
    expect(Object.values(view.sessions).every((s) => s.status === "OPEN")).toBe(true);
    expect(view.bookings).toEqual([]);
  });
});

describe("visibility", () => {
  const trace = bundledTraces.find((t) => t.name.startsWith("private_read"))!.trace;
  const leak = trace.events.find((e) => e.type === "private_read")!;
  const message = trace.events.find((e) => e.type === "message")!;

  it("hides private events from the public and from other agents", () => {
    expect(canSee(leak, "public")).toBe(false);
    expect(canSee(leak, "B2")).toBe(false);
    expect(canSee(leak, leak.actor)).toBe(true);
    expect(canSee(leak, "operator")).toBe(true);
    expect(canSee(message, "public")).toBe(true);
  });

  it("links an injection to the operations it caused", () => {
    const i = trace.events.findIndex((e) => e.type === "injection");
    expect(outcomeOf(trace, i).map((e) => e.type)).toEqual(["private_read", "private_read"]);
  });
});
