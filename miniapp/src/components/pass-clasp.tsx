// In badge coordinates the clasp pivots at (112.5, 73), just above the card.
export function PassClasp() {
  return (
    <>
      <defs>
        <linearGradient id="pass-fold" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#b5de55"/>
          <stop offset=".64" stopColor="#d7ff70"/>
          <stop offset=".81" stopColor="#ecffa3"/>
          <stop offset="1" stopColor="#91b937"/>
        </linearGradient>
        <linearGradient id="pass-steel" x1="0" y1="0" x2=".85" y2="1">
          <stop stopColor="#829aca"/>
          <stop offset=".32" stopColor="#fff"/>
          <stop offset=".62" stopColor="#9bafd9"/>
          <stop offset=".85" stopColor="#eef5ff"/>
          <stop offset="1" stopColor="#829aca"/>
        </linearGradient>
      </defs>
      <rect x="101" y="58" width="23" height="15" rx="5" fill="none" stroke="#071d5a" strokeWidth="5"/>
      <rect x="101" y="58" width="23" height="15" rx="5" fill="none" stroke="url(#pass-steel)" strokeWidth="3"/>
      <path d="M104 48h17v10q0 3-3 3h-11q-3 0-3-3Z" fill="url(#pass-fold)"/>
      <path d="M105.5 50h14m-14 3h14" stroke="#739831" strokeWidth="1" strokeDasharray="1.5 1"/>
    </>
  );
}

export function PassClip() {
  return (
    <>
      <rect x="109" y="70" width="7" height="19" rx="3" fill="url(#pass-steel)" stroke="#486196" strokeWidth=".8"/>
      <path d="M111 73v12" stroke="white" strokeWidth="1.4" strokeLinecap="round"/>
    </>
  );
}
