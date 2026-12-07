import { Icon, Logo, useEval, insights } from "./ui.jsx";

const FEATURES = [
  ["doc", "Filing text search", "Items 1, 1A, 7 and 7A of every 10-K"],
  ["db", "Guarded text-to-SQL", "Read-only, one view, 5 second limit"],
  ["layers", "Hybrid answers", "Calculated numbers plus the filing's own reasons"],
  ["list", "Citations and trace", "SQL, evidence and tool steps on every answer"],
];
const STEPS = [
  ["Ask", "Type a question in plain English. Optionally limit it to one company."],
  ["Route", "An AI router picks SQL, filing search or both. Forecasts and advice are refused."],
  ["Check", "Read the answer, then open the evidence, SQL and citations behind it."],
];

export default function Landing() {
  const ev = useEval();
  const stats = insights(ev);
  return (
    <div className="land">
      <header className="nav">
        <a href="#/" className="logoLink"><Logo /></a>
        <nav aria-label="Main">
          <a href="#features">Features</a>
          <a href="#how">How it works</a>
          <a href="#quality">Quality</a>
        </nav>
        <a className="btn pri" href="#/app">Open FinSight <Icon n="arrow" s={16} /></a>
      </header>

      <section className="lhero">
        <div>
          <span className="badge vi">AI-powered financial intelligence</span>
          <h1>Financial questions <span className="grad"> routed to the right source.</span></h1>
          <p className="lead muted">Ask about revenue, profit or cash flow for Alphabet, Amazon, Johnson &amp; Johnson, Coca-Cola and Tesla. Numbers come from SEC data, explanations from the filing text, and every answer shows its source.</p>
          <div className="row wrap">
            <a className="btn pri" href="#/app">Try FinSight <Icon n="arrow" s={16} /></a>
            <a className="btn" href="#how">See how it works</a>
          </div>
          <ul className="ticks">
            {["Exact numbers from SEC data", "Quoted filing passages", "SQL and tool trace shown"].map((t) => (
              <li key={t}><Icon n="check" s={16} /> {t}</li>
            ))}
          </ul>
        </div>
        <div className="preview card" aria-hidden="true">
          <p className="muted small">You asked</p>
          <p className="bubble">amazon operating income 2024</p>
          <div className="row"><span className="badge bl">SQL</span><span className="badge bl">Database</span></div>
          <p className="big">$68,593,000,000</p>
          <pre>SELECT operating_income_usd FROM annual_financial_metrics WHERE ticker = 'AMZN' AND fiscal_year = 2024</pre>
        </div>
      </section>

      <section id="features" className="strip">
        {FEATURES.map(([ic, t, d]) => (
          <div key={t}><Icon n={ic} s={26} /><b>{t}</b><span className="muted small">{d}</span></div>
        ))}
      </section>

      <section id="how" className="sec">
        <h2>From a question to a checked answer</h2>
        <p className="muted">Three steps, and the last one is yours.</p>
        <ol className="steps">
          {STEPS.map(([t, d], i) => (
            <li className="card" key={t}><span className="num">{i + 1}</span><b>{t}</b><span className="muted">{d}</span></li>
          ))}
        </ol>
      </section>

      <section id="quality" className="sec">
        <h2>Built to be checked</h2>
        <p className="muted">Measured on a frozen 60-question gold set. Some targets are not met yet, and the report says which.</p>
        {stats.length > 0 && (
          <ul className="insights card">
            {stats.map(([ic, t]) => <li key={t}><Icon n={ic} /> {t}</li>)}
          </ul>
        )}
        <div className="cta card">
          <div><b>Try it on a real question</b><p className="muted small">A question without a year is answered for fiscal 2025.</p></div>
          <a className="btn pri" href="#/app">Open FinSight <Icon n="arrow" s={16} /></a>
        </div>
      </section>

      <footer className="foot muted small">
        FinSight AI is a portfolio research prototype built on public SEC filings. It does not give forecasts, stock prices or investment advice.
      </footer>
    </div>
  );
}
