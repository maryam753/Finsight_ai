const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

async function j(path, opts) {
  const r = await fetch(BASE + path, opts);
  if (!r.ok) {
    let d = "";
    try { d = (await r.json()).detail; } catch { /* ignore */ }
    throw new Error(typeof d === "string" && d ? d : `Request failed (${r.status})`);
  }
  return r.json();
}

export const ask = (question, company_filters = null, fiscal_years = null) =>
  j("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, company_filters, fiscal_years }),
  });
export const getMetrics = (t) => j(`/metrics?ticker=${t}`);
export const getEval = () => j("/evaluation/summary");
export const getHealth = () => j("/health");
