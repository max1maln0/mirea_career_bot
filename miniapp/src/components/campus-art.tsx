type Subject = "calendar" | "chat" | "folder" | "profile";

// Small print-style illustrations share the pass colours and take no network requests.
export function CampusArt({ subject, className }: { subject: Subject; className: string }) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 160 128" fill="none">
      {subject === "calendar" && <g transform="rotate(-8 80 64)">
        <rect x="30" y="24" width="100" height="92" rx="10" fill="#132f86"/>
        <rect x="33" y="20" width="100" height="92" rx="10" fill="#fffdf5" stroke="#1b49c5" strokeWidth="2"/>
        <path d="M33 44V30q0-10 10-10h80q10 0 10 10v14Z" fill="#1b49c5"/>
        <path d="M53 12v16m30-16v16m30-16v16" stroke="#142443" strokeWidth="6" strokeLinecap="round"/>
        <path d="M48 58h70M48 76h70M48 94h70" stroke="#b5cafc" strokeWidth="9" strokeDasharray="10 10"/>
        <rect x="84" y="67" width="18" height="18" rx="5" fill="#1649cd"/>
        <path d="M66 74c10-21 56-23 51 3s-59 26-46-5" stroke="#1649cd" strokeWidth="2"/>
      </g>}
      {subject === "chat" && <>
        <g transform="rotate(10 100 48)">
          <path d="M61 15h64q14 0 14 14v31q0 13-13 13h-2l5 18-24-18H61q-14 0-14-14V29q0-14 14-14Z" fill="#b9cfff"/>
          <path d="M63 32h58M63 44h36" stroke="#244fb5" strokeWidth="5" strokeLinecap="round"/>
        </g>
        <g transform="rotate(-9 64 79)">
          <path d="M32 43h65q17 0 17 17v25q0 17-17 17H57l-24 13 3-13h-4q-16 0-16-17V60q0-17 16-17Z" fill="#1649cd"/>
          <path d="M39 72h51" stroke="white" strokeWidth="11" strokeLinecap="round" strokeDasharray="0 24"/>
        </g>
      </>}
      {subject === "folder" && <g transform="rotate(-7 80 64)">
        <path d="M18 37q0-8 9-8h32l13 11h56v69H18Z" fill="#123589"/>
        <g transform="rotate(16 93 62)">
          <path d="M55 12h70v83H55Z" fill="#fdfcf4" stroke="#7898df" strokeWidth="2"/>
          <path d="M66 29h32m-32 11h48" stroke="#6684cf" strokeWidth="5"/>
          <path d="M66 51h42" stroke="#6684cf" strokeWidth="3"/>
        </g>
        <path d="M18 109 26 61q1-7 9-7h105l-9 49q-1 6-7 6Z" fill="#2056de"/>
        <path d="M41 70h30" stroke="#b9cfff" strokeWidth="6"/>
      </g>}
      {subject === "profile" && <g transform="rotate(12 80 64)">
        <rect x="27" y="20" width="112" height="87" rx="10" fill="#14388e"/>
        <rect x="30" y="16" width="112" height="87" rx="10" fill="#fffef7" stroke="#1649cd" strokeWidth="2"/>
        <path d="M31 36V26q0-9 9-9h92q9 0 9 9v10" fill="#1649cd"/>
        <rect x="42" y="46" width="40" height="44" rx="4" fill="#c6d9fc"/>
        <circle cx="62" cy="61" r="9" fill="#1b49c5"/>
        <path d="M45 90a17 17 0 0 1 34 0" fill="#1b49c5"/>
        <path d="M92 51h39m-39 9h28m-28 9h36" stroke="#8fa9e1" strokeWidth="4"/>
        <path d="M74 24h24" stroke="white" strokeWidth="4" strokeLinecap="round"/>
      </g>}
      <g transform="rotate(-14 121 94)">
        <circle cx="121" cy="94" r="21" fill="#d7ff70" stroke="#fff" strokeWidth="2"/>
        <path d="m111 94 7 7 13-15" stroke="#162b55" strokeWidth="4"/>
      </g>
    </svg>
  );
}
