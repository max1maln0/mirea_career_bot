export function Switcher({ labels, second, change }: {
  labels: [string, string]; second: boolean; change: (value: boolean) => void;
}) {
  return <div className="grid grid-cols-2 gap-1 rounded-[14px] bg-[#e6ebf3] p-1">
    {labels.map((label, i) => <button key={i} type="button" aria-pressed={second === !!i}
      onClick={() => change(!!i)} className="min-h-10 rounded-[11px] text-sm font-semibold text-muted aria-pressed:bg-surface aria-pressed:text-ink aria-pressed:shadow-sm">
      {label}
    </button>)}
  </div>;
}
