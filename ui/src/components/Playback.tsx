interface Props {
  index: number;
  total: number;
  playing: boolean;
  speed: number;
  onIndex: (i: number) => void;
  onPlaying: (p: boolean) => void;
  onSpeed: (s: number) => void;
}

const Btn = ({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) => (
  <button aria-label={label} title={label} onClick={onClick}
    className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100">
    {children}
  </button>
);

export default function Playback({ index, total, playing, speed, onIndex, onPlaying, onSpeed }: Props) {
  const clamp = (i: number) => Math.max(0, Math.min(total - 1, i));
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Btn label="First step" onClick={() => onIndex(0)}>⏮</Btn>
      <Btn label="Previous step" onClick={() => onIndex(clamp(index - 1))}>◀</Btn>
      <button onClick={() => onPlaying(!playing)}
        className="h-9 rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white hover:bg-indigo-700">
        {playing ? "Pause" : index >= total - 1 ? "Replay" : "Play"}
      </button>
      <Btn label="Next step" onClick={() => onIndex(clamp(index + 1))}>▶</Btn>
      <Btn label="Last step" onClick={() => onIndex(total - 1)}>⏭</Btn>
      <input type="range" min={0} max={Math.max(0, total - 1)} value={index} onChange={(e) => onIndex(Number(e.target.value))}
        className="mx-2 min-w-[120px] flex-1 accent-indigo-600" aria-label="Trace position" />
      <span className="mono w-20 text-right text-xs text-slate-500">{index + 1} / {total}</span>
      <select value={speed} onChange={(e) => onSpeed(Number(e.target.value))}
        className="h-9 rounded-lg border border-slate-200 bg-white px-2 text-sm" aria-label="Playback speed">
        {[0.5, 1, 2, 4].map((s) => <option key={s} value={s}>{s}×</option>)}
      </select>
    </div>
  );
}
