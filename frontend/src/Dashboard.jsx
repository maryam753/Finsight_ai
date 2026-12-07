import { useEffect, useRef, useState } from "react";
import { ask, getHealth, getMetrics } from "./api.js";
import { Icon, Logo, Rich, usd, useEval, insights } from "./ui.jsx";

const TICKERS = { GOOGL: "Alphabet", AMZN: "Amazon", JNJ: "Johnson & Johnson", KO: "Coca-Cola", TSLA: "Tesla" };
const METRICS = [
  ["revenue_usd", "Revenue"],
  ["net_income_usd", "Net income"],
  ["operating_income_usd", "Operating income"],
  ["operating_cash_flow_usd", "Operating cash flow"],
];
const EXAMPLES = [
  ["Amazon operating income", "amazon operating income 2024"],
  ["Tesla and Elon Musk", "What does Tesla say about its reliance on Elon Musk?"],
  ["Amazon cash flow drivers", "What drove the increase in Amazon's operating cash flow in 2024?"],
  ["Highest net income", "Which company had the highest net income in 2025?"],
];
const ROUTES = { sql: ["SQL", "bl"], rag: ["Filing text", "gr"], hybrid: ["Hybrid", "vi"], clarify: ["Refusal / clarify", "am"] };

const Badge = ({ c, children }) => <span className={`badge ${c}`}>{children}</span>;
const factBadge = (k, t) => (k.startsWith("P") ? ["Filing", "gr"] : t.includes("calculated in Python") ? ["Python", "am"] : ["Database", "bl"]);
const cell = (v) => (v == null ? "NULL" : typeof v === "number" ? (Number.isInteger(v) ? v.toLocaleString("en-US") : String(v)) : String(v));
const change = (a, b) => (a == null || b == null || !b ? null : ((a - b) / Math.abs(b)) * 100);

function searchedFilings(resp) {
  const out = [];
  for (const t of resp.tool_trace || []) {
    if (t.tool === "vector_search") {
      const m = String(t.input || "").match(/^\s*([A-Z]+) fiscal (\d{4})/);
      if (m) out.push(`${m[1]} FY${m[2]}`);
    }
  }
  return out;
}

function Table({ cols, rows }) {
  return (
    <div className="scroll">
      <table>
        <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{cell(v)}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Answer({ resp, asked }) {
  const [tab, setTab] = useState("Evidence");
  const [label, color] = ROUTES[resp.route] || [resp.route, "vi"];
  const filings = searchedFilings(resp);
  const tabs = ["Evidence", "SQL", "Calculations", "Citations", "Tool trace"];
  const ev = Object.entries(resp.evidence || {});
  return (
    <div className="answer" aria-live="polite">
      <p className="muted small">You asked: {asked}</p>
      <div className="row wrap">
        <Badge c={color}>{label}</Badge>
        <span className="muted small">{(resp.latency_ms / 1000).toFixed(1)} s</span>
        {filings.length > 0 && <span className="muted small">Searched {filings.join(", ")}</span>}
      </div>
      {(resp.warnings || []).map((w, i) => <p key={i} className="warn">{w}</p>)}
      <p className="ans"><Rich text={resp.answer} /></p>
      <div className="tabs" role="tablist">
        {tabs.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>
      <div className="tabbody">
        {tab === "Evidence" && (ev.length ? ev.map(([k, v]) => {
          const [bl, bc] = factBadge(k, v);
          return <p key={k} className="fact"><b>{k}</b> <Badge c={bc}>{bl}</Badge> {v}</p>;
        }) : <p className="muted">No evidence list for this answer.</p>)}
        {tab === "SQL" && (resp.sql ? (
          <>
            <pre>{resp.sql}</pre>
            {resp.result?.rows?.length > 0 && <Table cols={resp.result.columns} rows={resp.result.rows} />}
          </>
        ) : <p className="muted">No SQL was run for this question.</p>)}
        {tab === "Calculations" && (resp.calculations?.length ? <pre>{JSON.stringify(resp.calculations, null, 2)}</pre> : <p className="muted">No calculation was needed.</p>)}
        {tab === "Citations" && (resp.citations?.length ? resp.citations.map((c, i) => (
          <div key={i} className="cite">
            <b>{c.chunk_id || c.fact_id}</b> <span className="muted small">{c.page_or_section || ""}</span>{" "}
            {c.source_url && <a href={c.source_url} target="_blank" rel="noreferrer">Open filing</a>}
            <blockquote>{c.quoted_evidence}</blockquote>
          </div>
        )) : <p className="muted">No filing passages were cited.</p>)}
        {tab === "Tool trace" && (resp.tool_trace?.length
          ? <Table cols={["Tool", "Summary", "ms"]} rows={resp.tool_trace.map((t) => [t.tool, t.summary, Math.round(t.elapsed_ms)])} />
          : <p className="muted">No tool steps recorded.</p>)}
      </div>
    </div>
  );
}

function Trend({ rows, metric }) {
  const pts = rows.filter((r) => r[metric] != null);
  if (pts.length < 2) return <p className="muted">Not enough data for this metric.</p>;
  const W = 440, H = 200, P = 40;
  const vs = pts.map((p) => p[metric]);
  const lo = Math.min(...vs) * 0.9, hi = Math.max(...vs) * 1.05;
  const x = (i) => P + (i * (W - 2 * P)) / (pts.length - 1);
  const y = (v) => H - P - ((v - lo) / (hi - lo || 1)) * (H - 2 * P);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p[metric])}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="trend" role="img" aria-label="Trend by fiscal year">
      <defs>
        <linearGradient id="ar" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#7c4dff" stopOpacity=".45" />
          <stop offset="1" stopColor="#7c4dff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${line} L${x(pts.length - 1)},${H - P} L${x(0)},${H - P}Z`} fill="url(#ar)" />
      <path d={line} fill="none" stroke="#a78bfa" strokeWidth="2.5" />
      {pts.map((p, i) => (
        <g key={p.fiscal_year}>
          <circle cx={x(i)} cy={y(p[metric])} r="5" fill="#0a0817" stroke="#38d9ff" strokeWidth="2" />
          <text x={x(i)} y={y(p[metric]) - 12} textAnchor="middle" fill="#f1eeff" fontSize="12" fontWeight="700">{usd(p[metric])}</text>
          <text x={x(i)} y={H - 14} textAnchor="middle" fill="#a79fd0" fontSize="12">FY{p.fiscal_year}</text>
        </g>
      ))}
    </svg>
  );
}

function Evaluation() {
  const ev = useEval();
  if (!ev) return <p className="muted top">Loading evaluation summary… (needs the API running)</p>;
  const b = ev.results_before_fixes, a = ev.results_after_fixes, ab = ev.ablation_answer_level_proxy.sql_answer_correct;
  const rows = [
    ["Routing (AI router)", `${b.routing.ai_router_correct}/${b.routing.of}`, `${a.routing.correct}/${a.routing.of}`],
    ["SQL rows correct", b.sql.rows_returned_correct, a.sql.rows_returned_correct],
    ["SQL answer text correct", `${b.sql.answer_text_correct_pct}%`, a.sql.answer_text_correct],
    ["Key chunk among passages used", `${b.retrieval.end_to_end_key_chunk_pct}%`, a.retrieval.key_chunk_among_passages_used],
    ["Median latency", `${b.latency_seconds.median_all} s`, `${a.latency_seconds.median_all} s`],
    ["Median latency, hybrid", `${b.latency_seconds.median_hybrid} s`, `${a.latency_seconds.median_hybrid} s`],
  ];
  const bars = [["Plain RAG", ab.plain_rag], ["Keyword-rules router", ab.rules_router], ["Full FinSight", ab.full_system]];
  return (
    <>
      <section className="card span">
        <h2>Gold-set results</h2>
        <p className="muted small">{ev.gold_set.name}: {ev.gold_set.questions} questions, {ev.gold_set.runs_per_question} runs each. Model: {ev.model.name} on {ev.model.provider}.</p>
        <Table cols={["Measure", "Before fixes", "After fixes"]} rows={rows} />
        <p className="muted small">{a.label}</p>
      </section>
      <section className="card">
        <h2>Compared with simpler systems</h2>
        <p className="muted small">Database questions answered correctly, out of 20.</p>
        {bars.map(([n, v]) => {
          const k = Number(String(v).split("/")[0]);
          return (
            <div key={n} className="bar"><span>{n}</span><i style={{ width: `${(k / 20) * 100}%` }} /><b>{v}</b></div>
          );
        })}
      </section>
      <section className="card">
        <h2>Limits to keep in mind</h2>
        <ul className="plain">
          <li>The gold questions were written by the assistant, not by an independent author.</li>
          <li>{ev.held_out_gold_set}.</li>
          <li>Item 8 (financial statement notes) is not indexed.</li>
          <li>A question without a year is answered for fiscal 2025.</li>
        </ul>
      </section>
    </>
  );
}

export default function Dashboard() {
  const [view, setView] = useState("overview");
  const [ticker, setTicker] = useState("AMZN");
  const [rows, setRows] = useState([]);
  const [mErr, setMErr] = useState("");
  const [metric, setMetric] = useState("revenue_usd");
  const [q, setQ] = useState("");
  const [only, setOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [cur, setCur] = useState(null);
  const [recent, setRecent] = useState([]);
  const [health, setHealth] = useState("");
  const input = useRef(null);
  const ev = useEval();

  useEffect(() => { getHealth().then((h) => setHealth(h.status)).catch(() => setHealth("offline")); }, []);
  useEffect(() => {
    setMErr("");
    getMetrics(ticker).then((d) => setRows([...d.rows].sort((a, b) => a.fiscal_year - b.fiscal_year))).catch(() => { setRows([]); setMErr("Could not load metrics. Check that the API is running and has the /metrics endpoint."); });
  }, [ticker]);

  const run = async (text) => {
    const question = text.trim();
    if (question.length < 3 || busy) return;
    setBusy(true); setErr("");
    try {
      const r = await ask(question, only ? [ticker] : null, null);
      setCur({ resp: r, asked: question });
      setRecent((p) => [{ question, resp: r }, ...p.filter((x) => x.question !== question)].slice(0, 6));
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const pick = (t) => { setQ(t); run(t); };

  const last = rows[rows.length - 1], prev = rows[rows.length - 2];
  const healthC = health === "ok" ? "gr" : health === "degraded" ? "am" : "rd";

  return (
    <div className="shell">
      <aside className="side">
        <a href="#/" className="logoLink"><Logo /></a>
        <nav>
          <button className={view === "overview" ? "nav on" : "nav"} onClick={() => setView("overview")}><Icon n="home" /> Overview</button>
          <button className={view === "eval" ? "nav on" : "nav"} onClick={() => setView("eval")}><Icon n="bars" /> Evaluation</button>
        </nav>
        <div className="sidenote card">
          <b>Read-only prototype</b>
          <p className="muted small">10-K filings of Alphabet, Amazon, Johnson &amp; Johnson, Coca-Cola and Tesla, fiscal 2023 to 2025. Not investment advice.</p>
          <a className="small" href="#/"><Icon n="back" s={14} /> Back to home</a>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <h1>{view === "overview" ? "Overview" : "Evaluation"}</h1>
          {health && <Badge c={healthC}>{health === "ok" ? "API online" : health === "degraded" ? "API degraded" : "API offline"}</Badge>}
        </header>

        {view === "eval" ? <Evaluation /> : (
          <>
            <div className="stack">
              <section className="card hero">
                <div>
                  <Badge c="vi">AI financial assistant</Badge>
                  <h2>Your AI co-pilot for <span className="grad">10-K analysis</span></h2>
                  <p className="muted">Ask about revenue, profit, cash flow or what the filings say. Every answer shows its SQL, evidence and tool trace.</p>
                  <button className="btn pri" onClick={() => input.current?.focus()}><Icon n="spark" s={16} /> Ask FinSight</button>
                </div>
                <div className="docs" aria-hidden="true"><i>10-Q</i><i className="mid">10-K</i><i>Annual</i></div>
              </section>

              <section className="card">
                <h2><Icon n="spark" /> FinSight assistant</h2>
                <div className="chips">
                  {EXAMPLES.map(([l, t]) => <button key={l} className="chip" onClick={() => pick(t)} disabled={busy}>{l}</button>)}
                </div>
                <form className="ask" onSubmit={(e) => { e.preventDefault(); run(q); }}>
                  <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} placeholder="Ask a financial question…" aria-label="Your question" />
                  <button className="btn pri" disabled={busy || q.trim().length < 3} aria-label="Ask"><Icon n="send" s={16} /></button>
                </form>
                <label className="only small muted"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} /> Only search {TICKERS[ticker]} ({ticker})</label>
                {busy && <p className="muted pulse">Working… hybrid questions can take 20 to 35 seconds.</p>}
                {err && <p className="warn">{err}</p>}
                {cur && !busy && <Answer key={cur.resp.request_id} {...cur} />}
              </section>

              <section className="card">
                <h2><Icon n="list" /> Recent questions <span className="muted small">this session</span></h2>
                {recent.length === 0 ? <p className="muted">Questions you ask will appear here.</p> : recent.map((r) => {
                  const [l, c] = ROUTES[r.resp.route] || [r.resp.route, "vi"];
                  return (
                    <div className="recent" key={r.question}>
                      <span>{r.question}</span><Badge c={c}>{l}</Badge>
                      <button className="btn" onClick={() => setCur({ resp: r.resp, asked: r.question })}>View answer</button>
                    </div>
                  );
                })}
              </section>
            </div>

            <div className="stack">
              <section className="card">
                <div className="row between">
                  <h2>Quick metrics</h2>
                  <select value={ticker} onChange={(e) => setTicker(e.target.value)} aria-label="Company">
                    {Object.entries(TICKERS).map(([t, n]) => <option key={t} value={t}>{t} · {n}</option>)}
                  </select>
                </div>
                {mErr ? <p className="warn">{mErr}</p> : (
                  <div className="kpis">
                    {METRICS.map(([k, l]) => {
                      const d = last && prev ? change(last[k], prev[k]) : null;
                      return (
                        <div className="kpi" key={k}>
                          <span className="muted small">{l}</span>
                          <b>{usd(last?.[k])}</b>
                          <span className={d == null ? "muted small" : d >= 0 ? "up small" : "down small"}>
                            {d == null ? "no prior year" : `${d >= 0 ? "▲" : "▼"} ${d >= 0 ? "+" : ""}${d.toFixed(1)}%`}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
                {last && <p className="muted small">FY{last.fiscal_year}, change against FY{prev?.fiscal_year ?? "—"}. Source: SEC filings.</p>}
              </section>

              <section className="card">
                <div className="row between">
                  <h2>Trend</h2>
                  <select value={metric} onChange={(e) => setMetric(e.target.value)} aria-label="Metric">
                    {METRICS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                  </select>
                </div>
                <Trend rows={rows} metric={metric} />
              </section>

              <section className="card">
                <h2><Icon n="spark" /> Measured quality</h2>
                {insights(ev).length === 0 ? <p className="muted">Evaluation summary not available.</p> : (
                  <ul className="insights">
                    {insights(ev).map(([ic, t]) => <li key={t}><Icon n={ic} /> {t}</li>)}
                  </ul>
                )}
                {ev && <p className="muted small">{ev.results_after_fixes.label}.</p>}
              </section>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
