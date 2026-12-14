import { PassClasp, PassClip } from "./pass-clasp";

// The lanyard hangs from the edge of the banner. No external image request.
export function CareerPass() {
  return (
    <svg aria-hidden="true" viewBox="0 0 160 245" className="pointer-events-none absolute top-0 right-0 h-full w-[43%]" preserveAspectRatio="xMaxYMin meet">
      <defs>
        <linearGradient id="pass-back" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#d0fa70"/>
          <stop offset=".58" stopColor="#b4e554"/>
          <stop offset="1" stopColor="#70992c"/>
        </linearGradient>
        <linearGradient id="pass-front" gradientUnits="userSpaceOnUse" x1="109" y1="22" x2="126" y2="26">
          <stop stopColor="#a0cf43"/>
          <stop offset=".12" stopColor="#ccf866"/>
          <stop offset=".72" stopColor="#dfff83"/>
          <stop offset=".94" stopColor="#d1fb62"/>
          <stop offset="1" stopColor="#a5d248"/>
        </linearGradient>
      </defs>
      <g transform="rotate(13 108 125)">
        {/* The rear strap tucks under the front one at the stitched fold. */}
        <path d="M51 -22h21l47 72-16 5Z M117 -22h19l-17 79h-18Z" fill="#0b3295" opacity=".65"/>
        <path d="M54 -22h21l46 70v10h-17V49Z" fill="url(#pass-back)"/>
        <path d="m58 -21 47 67m-33-67 43 66" fill="none" stroke="#638c27" strokeOpacity=".6" strokeDasharray="2 2"/>
        <path d="m55-21 48 68" stroke="#dfff8c" strokeWidth="1.3"/>
        <path d="m106 25 15 23v6h-17l-2-8Z" fill="#527719" opacity=".36"/>
        <path d="M119-22h19l-17 71v8h-17v-8Z" fill="url(#pass-front)"/>
        <path d="M121-20 106 49m29-69-16 69" stroke="#739331" strokeOpacity=".7" strokeWidth=".9" strokeDasharray="2 2"/>
        <PassClasp/>
        <rect x="53" y="84" width="111" height="145" rx="8" fill="#0b3295"/>
        <rect x="57" y="78" width="111" height="145" rx="8" fill="#faf8ef"/>
        <rect x="96" y="84" width="33" height="6" rx="3" fill="#0d3eb9"/>
        <PassClip/>
        <path fill="#172857" d="M70 101h76v5H70zm0 9h52v3H70z"/>
        <rect x="70" y="124" width="47" height="54" rx="3" fill="#c6d9fc"/>
        <g fill="#2050cb">
          <circle cx="93" cy="142" r="11"/>
          <path d="M73 178c1-30 39-30 41 0Z"/>
        </g>
        <path d="M126 128h28m-28 9h20m-20 9h26" stroke="#6981a5" strokeWidth="3"/>
        <path d="M57 190h111" stroke="#8e99b2" strokeDasharray="4 3"/>
        <path d="M70 206h80" stroke="#16223d" strokeWidth="14" strokeDasharray="1 2 3 2 2 2 1 4 5 1"/>
        <g transform="rotate(-26 133 173)">
          <circle cx="133" cy="173" r="21" fill="#d7ff70" stroke="#faf8ef" strokeWidth="3"/>
          <path d="M123 174h19m-9-9 9 9-9 9" stroke="#152553" strokeWidth="4" fill="none"/>
        </g>
      </g>
    </svg>
  );
}
