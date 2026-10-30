import type { TraceFile } from "./types";

// Every trace produced by `python -m parley.demo` under traces/phase1 is bundled at build time.
const modules = import.meta.glob<TraceFile>("../../traces/phase1/*.json", { eager: true, import: "default" });

export const bundledTraces: { name: string; trace: TraceFile }[] = Object.entries(modules)
  .map(([path, trace]) => ({ name: path.split("/").pop()!.replace(/\.json$/, ""), trace }))
  .sort((a, b) => a.name.localeCompare(b.name));
