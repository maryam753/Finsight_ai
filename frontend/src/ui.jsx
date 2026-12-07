import { useEffect, useState } from "react";
import { getEval } from "./api.js";

const P = {
  home: "M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z",
  bars: "M5 21V10M12 21V3M19 21v-7",
  spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 17l.8 2.2L22 20l-2.2.8L19 23l-.8-2.2L16 20l2.2-.8z",
  send: "M22 2L11 13M22 2l-7 20-4-9-9-4z",
  doc: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 13h6M9 17h6",
  db: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6",
  layers: "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5M3 18l9 5 9-5",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  check: "M5 12l5 5 9-10",
  arrow: "M5 12h14M13 6l6 6-6 6",
  back: "M19 12H5M11 6l-6 6 6 6",
};

export const Icon = ({ n, s = 18 }) => (
  <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={P[n]} />
  </svg>
);

export const Logo = () => (
  <span className="logo">
    <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
      <defs>
        <linearGradient id="lg" x1="0" y1="1" x2="1" y2="0">
          <stop stopColor="#7c4dff" />
          <stop offset="1" stopColor="#38d9ff" />
        </linearGradient>
      </defs>
      <rect x="2" y="16" width="5" height="10" rx="1.5" fill="url(#lg)" />
      <rect x="10" y="10" width="5" height="16" rx="1.5" fill="url(#lg)" />
      <rect x="18" y="3" width="5" height="23" rx="1.5" fill="url(#lg)" />
    </svg>
    FinSight AI
  </span>
);

export const usd = (v) => {
  if (v == null) return "—";
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  return a >= 1e9 ? `${s}$${(a / 1e9).toFixed(1)}B` : `${s}$${(a / 1e6).toFixed(0)}M`;
};

export function Rich({ text = "" }) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((p, i) =>
    p.length > 4 && p.startsWith("**") && p.endsWith("**") ? <b key={i}>{p.slice(2, -2)}</b> : p
  );
}

export function useEval() {
  const [s, setS] = useState(null);
  useEffect(() => { getEval().then(setS).catch(() => {}); }, []);
  return s;
}

export function insights(ev) {
  const a = ev?.results_after_fixes;
  if (!a) return [];
  return [
    ["spark", `Routing: ${a.routing.correct} of ${a.routing.of} questions went to the right tool`],
    ["db", `SQL rows correct ${a.sql.rows_returned_correct}; answer text correct ${a.sql.answer_text_correct}`],
    ["check", `${a.number_scan.unmatched_numbers} unmatched numbers in ${a.number_scan.answers_with_numbers} scanned answers`],
    ["bars", `Median answer time ${a.latency_seconds.median_all} s (hybrid ${a.latency_seconds.median_hybrid} s)`],
  ];
}
