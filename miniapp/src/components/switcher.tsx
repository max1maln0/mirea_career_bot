export function Switcher({ labels, second, change }: {
  labels: [string, string]; second: boolean; change: (value: boolean) => void;
}) {
  return <div className="grid grid-cols-2 border-b border-line">
    {labels.map((label, i) => <button key={i} type="button" aria-pressed={second === !!i}
      onClick={() => change(!!i)} className="-mb-px min-h-12 border-b-[3px] border-transparent text-[15px] font-medium text-muted aria-pressed:border-brand aria-pressed:font-semibold aria-pressed:text-brand">
      {label}
    </button>)}
  </div>;
}
