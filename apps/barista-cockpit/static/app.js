/* Kōwhai Barista Cockpit: vanilla JS front end (no build step). Colours mirror tokens.css. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const cache = {};

const C = {
  indigo: "#6366F1", indigoText: "#818CF8", teal: "#10B981", sky: "#38BDF8",
  rose: "#F43F5E", amber: "#FBBF24", muted: "#94A3B8", text: "#F1F5F9", bg: "#0B1120",
};
const CAFE_COLORS = {
  "KC-AKL-01": C.sky,
  "KC-WLG-01": C.indigoText,
  "KC-CHC-01": C.teal,
  "KC-ZQN-01": "#E2E8F0",
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

const nzd = (v) => (v == null ? "–" : `${Number(v) < 0 ? "-" : ""}$${Math.abs(Number(v)).toLocaleString("en-NZ", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
const fmt = (v, d = 1) => (v == null ? "–" : Number(v).toFixed(d));
const temp = (v) => (v == null ? "–" : `${v > 0 ? "+" : ""}${Number(v).toFixed(1)}°C`);

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return body;
}

function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove("show"), 3200);
}

function countUp(el, target, formatter, duration = 1100) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.textContent = formatter(target);
    return;
  }
  const start = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - p, 3);
    el.textContent = formatter(target * eased);
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function table(columns, rows, emptyText = "No rows yet.") {
  if (!rows || !rows.length) return `<p class="empty">${esc(emptyText)}</p>`;
  const head = columns.map((c) => `<th>${esc(c.label)}</th>`).join("");
  const body = rows.map((r) => `<tr>${columns.map((c) => {
    const raw = r[c.key];
    const html = c.render ? c.render(raw, r) : esc(raw ?? "–");
    return `<td class="${c.num ? "num" : ""}">${html}</td>`;
  }).join("")}</tr>`).join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

/* ------------------------------------------------------------------ tabs */
function moveIndicator() {
  const active = $(".tab.active");
  const ind = $(".tab-indicator");
  if (!active || !ind) return;
  ind.style.width = `${active.offsetWidth - 16}px`;
  ind.style.transform = `translateX(${active.offsetLeft + 8}px)`;
}

const loaders = { pulse: loadPulse, quarantine: loadGlass, audit: loadAudit, genie: () => {} };
const LEGACY_TABS = { glass: "quarantine" };

function showTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${name}`));
  moveIndicator();
  loaders[name]?.();
  history.replaceState(null, "", `#${name}`);
}

/* ------------------------------------------------------------------ health */
async function loadHealth() {
  try {
    const h = await api("/api/health");
    const badge = $("#mode-badge");
    badge.className = `badge ${h.mode === "live" ? "badge-live" : "badge-demo"}`;
    badge.innerHTML = `<i></i><b>${h.mode === "live" ? "Live · Databricks" : "Demo · seed 42"}</b>`;
    badge.title = h.engine;
    $("#catalog-chip").textContent = `catalog: ${h.catalog}`;
    const by = $("#triage-by");
    if (h.user || h.mode === "live") {
      by.value = h.user || "your Databricks sign-in";
      by.readOnly = true;
      $("#triage-by-hint").textContent = "Signed in as this user. The log records it automatically.";
    }
  } catch (e) {
    toast(`Health check failed: ${e.message}`, true);
  }
}

/* ------------------------------------------------------------------ pulse */
async function loadPulse() {
  if (cache.kpis) return;
  try {
    cache.kpis = await api("/api/kpis");
  } catch (e) {
    $("#kpi-grid").innerHTML = `<p class="empty">Could not load KPIs: ${esc(e.message)}</p>`;
    return;
  }
  const { fleet, cafes, daily, source } = cache.kpis;
  $("#kpi-source").textContent = `source: ${source}`;

  const kpis = [
    { label: "Money taken", value: fleet.net_revenue_nzd, f: nzd, sub: `${fleet.cafe_count} cafés · paid orders only`, accent: C.indigo },
    { label: "Paid orders", value: fleet.paid_order_count, f: (v) => Math.round(v).toLocaleString(), sub: `${fleet.voided_or_refunded_count} voided or refunded`, accent: C.teal },
    { label: "Iced drinks", value: fleet.avg_iced_drink_share_pct ?? 0, f: (v) => `${v.toFixed(1)}%`, sub: `of drinks · avg temp ${temp(fleet.avg_temp_c)}`, accent: C.sky },
    { label: "Voided or refunded", value: fleet.void_refund_rate_pct ?? 0, f: (v) => `${v.toFixed(1)}%`, sub: "of all order lines", accent: C.muted },
  ];
  $("#kpi-grid").innerHTML = kpis.map((k, i) => `
    <div class="kpi" style="--accent:${k.accent}; animation-delay:${i * 90}ms">
      <div class="kpi-label">${esc(k.label)}</div>
      <div class="kpi-value" data-i="${i}">0</div>
      <div class="kpi-sub">${esc(k.sub)}</div>
    </div>`).join("");
  kpis.forEach((k, i) => countUp($(`.kpi-value[data-i="${i}"]`), Number(k.value) || 0, k.f));

  $("#cafe-grid").innerHTML = cafes.map((c, i) => {
    const iced = c.iced_drink_share_pct ?? 0;
    const t = c.latest_temp_c;
    return `
    <article class="cafe" style="animation-delay:${200 + i * 90}ms">
      <div class="cafe-top">
        <div><div class="cafe-city">${esc(c.city)}</div><div class="cafe-id">${esc(c.store_id)}</div></div>
        <div class="cafe-temp"><b>${esc(temp(t))}</b><small>Open-Meteo · ${esc(c.latest_date)}</small></div>
      </div>
      <div class="cafe-stats">
        <div>Money taken<b>${esc(nzd(c.net_revenue_nzd))}</b></div>
        <div>Paid orders<b>${esc(c.paid_order_count)}</b></div>
        <div>Rainfall<b>${esc(fmt(c.total_precip_mm))} mm</b></div>
        <div>Void/refund<b>${esc(fmt(c.void_refund_rate_pct))}%</b></div>
      </div>
      <div class="mix-label"><span>Hot ${esc(fmt(100 - iced))}%</span><span>Iced ${esc(fmt(iced))}%</span></div>
      <div class="mix-bar"><div class="mix-hot" data-w="${100 - iced}"></div><div class="mix-iced" data-w="${iced}"></div></div>
    </article>`;
  }).join("");
  requestAnimationFrame(() => setTimeout(() => {
    $$(".mix-hot, .mix-iced").forEach((el) => { el.style.width = `${el.dataset.w}%`; });
  }, 250));

  renderScatter(daily);
}

function renderScatter(daily) {
  const pts = daily.filter((d) => d.avg_temp_c != null && d.iced_drink_share_pct != null);
  if (!pts.length) {
    $("#scatter").innerHTML = '<p class="empty">No weather-matched days yet.</p>';
    return;
  }
  const W = 900, H = 300, P = { l: 52, r: 20, t: 16, b: 40 };
  const xs = pts.map((p) => p.avg_temp_c), ys = pts.map((p) => p.iced_drink_share_pct);
  const x0 = Math.floor(Math.min(...xs) - 1), x1 = Math.ceil(Math.max(...xs) + 1);
  const y1 = Math.ceil((Math.max(...ys) + 5) / 10) * 10;
  const sx = (v) => P.l + ((v - x0) / (x1 - x0)) * (W - P.l - P.r);
  const sy = (v) => H - P.b - (v / y1) * (H - P.t - P.b);

  // least-squares trend line
  const n = pts.length, mx = xs.reduce((a, b) => a + b, 0) / n, my = ys.reduce((a, b) => a + b, 0) / n;
  const slope = xs.reduce((a, x, i) => a + (x - mx) * (ys[i] - my), 0) / (xs.reduce((a, x) => a + (x - mx) ** 2, 0) || 1);
  const yAt = (x) => Math.max(0, my + slope * (x - mx));

  let grid = "";
  for (let y = 0; y <= y1; y += 10) {
    grid += `<line class="grid" x1="${P.l}" x2="${W - P.r}" y1="${sy(y)}" y2="${sy(y)}"/><text x="${P.l - 10}" y="${sy(y) + 4}" text-anchor="end">${y}%</text>`;
  }
  for (let x = x0; x <= x1; x += 2) {
    grid += `<text x="${sx(x)}" y="${H - P.b + 18}" text-anchor="middle">${x}°C</text>`;
  }
  const dots = pts.map((p, i) => `
    <circle class="dot" cx="${sx(p.avg_temp_c)}" cy="${sy(p.iced_drink_share_pct)}" r="7" style="animation-delay:${0.3 + i * 0.04}s" fill="${CAFE_COLORS[p.store_id] || C.text}" fill-opacity=".9" stroke="${C.bg}" stroke-width="2">
      <title>${esc(p.city)} ${esc(p.sales_date)}: ${temp(p.avg_temp_c)}, ${fmt(p.iced_drink_share_pct)}% iced, ${nzd(p.net_revenue_nzd)}</title>
    </circle>`).join("");
  const cities = [...new Map(pts.map((p) => [p.store_id, p.city])).entries()];
  $("#scatter").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Temperature versus iced drink share">
      ${grid}
      <line class="axis" x1="${P.l}" x2="${W - P.r}" y1="${H - P.b}" y2="${H - P.b}"/>
      <line x1="${sx(x0)}" y1="${sy(yAt(x0))}" x2="${sx(x1)}" y2="${sy(yAt(x1))}" stroke="url(#trend)" stroke-width="3" stroke-linecap="round" class="trend"/>
      <defs><linearGradient id="trend"><stop offset="0" stop-color="${C.indigo}"/><stop offset="1" stop-color="${C.sky}"/></linearGradient></defs>
      ${dots}
    </svg>
    <div class="legend">${cities.map(([id, city]) => `<span><i style="background:${CAFE_COLORS[id] || C.text}"></i>${esc(city)}</span>`).join("")}
      <span>— trend: ${slope >= 0 ? "+" : ""}${fmt(slope)} pts iced share per °C warmer</span></div>`;
}

/* ------------------------------------------------------------------ glass box */
async function getQuarantine() {
  if (!cache.quarantine) cache.quarantine = await api("/api/quarantine");
  return cache.quarantine;
}
async function getContracts(force = false) {
  if (!cache.contracts || force) cache.contracts = await api("/api/contracts");
  return cache.contracts;
}

async function loadGlass() {
  if (cache.glassRendered) return;
  let q, c;
  try {
    [q, c] = await Promise.all([getQuarantine(), getContracts()]);
  } catch (e) {
    toast(`Could not load quarantine data: ${e.message}`, true);
    return;
  }
  cache.glassRendered = true;

  const bad = q.quarantine_fridge_telemetry[0];
  if (bad) {
    $("#bad-id").textContent = bad.reading_id;
    $("#bad-temp").textContent = temp(bad.milk_temp_c);
    $("#bad-reason").textContent = bad.quarantine_reason;
  }
  const alert = q.cold_chain_alerts[0];
  if (alert) {
    $("#alert-id").textContent = alert.reading_id;
    $("#alert-temp").textContent = temp(alert.milk_temp_c);
    $("#alert-store").textContent = `${alert.store_id} · ${alert.fridge_id}`;
    $("#alert-detail").textContent = `door open ${alert.door_open_seconds} s · ${alert.cold_chain_status}`;
  }

  const badVal = (field) => (v, r) => (String(r.quarantine_reason || "").includes(field) ? `<span class="bad-val">${esc(v)}</span>` : esc(v));
  $("#orders-table").innerHTML = table([
    { key: "order_id", label: "Order", render: (v) => `<span class="mono">${esc(v)}</span>` },
    { key: "store_id", label: "Store", render: badVal("store_id") },
    { key: "quantity", label: "Qty", num: true, render: badVal("quantity") },
    { key: "order_total_nzd", label: "Total", num: true, render: (v, r) => badVal("order_total")(nzd(v), r) },
    { key: "quarantine_reason", label: "Rule it broke", render: (v) => `<code>${esc(v)}</code>` },
  ], q.quarantine_orders, "No quarantined orders. Every POS row passed its contract.");

  $("#pii-table").innerHTML = table([
    { key: "member_id", label: "Member", render: (v) => `<span class="mono">${esc(v)}</span>` },
    { key: "full_name", label: "Name" },
    { key: "customer_email", label: "Email (masked)", render: (v) => `<span class="masked">${esc(v)}</span>` },
    { key: "tier", label: "Tier", render: (v) => `<span class="pill pill-info">${esc(v)}</span>` },
  ], q.masked_loyalty_members);

  renderInspector(c.linkml_rules);
}

function highlightYaml(text) {
  return esc(text)
    .replace(/^(\s*)([\w_]+):/gm, '$1<span class="k">$2</span>:')
    .replace(/(&#39;[^\n]*?&#39;)/g, '<span class="s">$1</span>')
    .replace(/: (-?\d+(?:\.\d+)?|true|false)$/gm, ': <span class="n">$1</span>');
}

function highlightSql(text) {
  return esc(text)
    .replace(/\b(IS NOT NULL|IS NULL|RLIKE|IN|OR|AND|NOT)\b/g, '<span class="kw">$1</span>')
    .replace(/(&#39;.*?&#39;)/g, '<span class="s">$1</span>')
    .replace(/(&[lg]t;=?) (-?\d+(?:\.\d+)?)/g, '$1 <span class="n">$2</span>');
}

function renderInspector(rules) {
  const tables = rules?.tables || [];
  if (!tables.length) {
    $(".inspector-body").innerHTML = '<p class="empty">generated/ldp_expectations.json not found. Run kowhai-compile.</p>';
    return;
  }
  const pickTable = (idx) => {
    $$("#table-chips .chip").forEach((el, i) => el.classList.toggle("active", i === idx));
    const t = tables[idx];
    $("#slot-list").innerHTML = t.slots.map((s, i) => `<li data-i="${i}">${esc(s.column)}<span>${s.spark_rules.length}</span></li>`).join("");
    $$("#slot-list li").forEach((li) => li.addEventListener("click", () => pickSlot(t, Number(li.dataset.i))));
    const firstRich = t.slots.findIndex((s) => s.spark_rules.length > 2);
    pickSlot(t, firstRich >= 0 ? firstRich : 0);
  };
  const pickSlot = (t, i) => {
    $$("#slot-list li").forEach((li) => li.classList.toggle("active", Number(li.dataset.i) === i));
    const s = t.slots[i];
    $("#slot-yaml").innerHTML = highlightYaml(s.linkml_yaml);
    $("#slot-rules").innerHTML = s.spark_rules.length
      ? s.spark_rules.map((r, k) => `<div class="rule" style="animation-delay:${k * 60}ms"><div class="rule-name"><span class="pill rule-tag${r.action === "warn" ? " warn" : ""}" title="${r.action === "warn" ? "Row is kept; the violation is counted" : "Row is dropped and quarantined"}">${r.action === "warn" ? "WARN" : "DROP"}</span> ${esc(r.name)} · from ${esc(r.source_rule)}</div><pre class="code">${highlightSql(r.sql)}</pre></div>`).join("")
      : '<p class="empty">Optional and unconstrained, so no expectation is generated.</p>';
  };
  $("#table-chips").innerHTML = tables.map((t) => `<button class="chip mono" type="button">${esc(t.table)} · ${t.rule_count} rules</button>`).join("");
  $$("#table-chips .chip").forEach((el, i) => el.addEventListener("click", () => pickTable(i)));
  const fridgeIdx = tables.findIndex((t) => t.table.endsWith("silver_fridge_telemetry"));
  pickTable(fridgeIdx >= 0 ? fridgeIdx : 0);
}

/* ------------------------------------------------------------------ audit & triage */
async function loadAudit() {
  try {
    const [c, q] = await Promise.all([getContracts(), getQuarantine()]);
    renderAudit(c);
    fillTriageOptions(q);
  } catch (e) {
    toast(`Could not load audit data: ${e.message}`, true);
  }
  loadTriage();
}

function renderAudit(c) {
  const s = c.summary;
  const cards = [
    { label: "Tables keeping their promise", value: `${s.passed}/${s.contracts}`, sub: "latest run", accent: C.teal },
    { label: "Checks run", value: s.checks_total, sub: "columns · unique IDs · rules · privacy", accent: C.indigo },
    { label: "Checks failed", value: s.checks_failed, sub: s.checks_failed ? "needs attention" : "all green", accent: s.checks_failed ? C.rose : C.teal },
    { label: "Warnings", value: s.checks_warned || 0, sub: s.checks_warned ? "reported, not failing (e.g. stale table)" : "none", accent: s.checks_warned ? C.amber : C.teal },
  ];
  $("#audit-summary").innerHTML = cards.map((k, i) => `
    <div class="kpi" style="--accent:${k.accent}; animation-delay:${i * 80}ms">
      <div class="kpi-label">${esc(k.label)}</div><div class="kpi-value">${esc(k.value)}</div><div class="kpi-sub">${esc(k.sub)}</div>
    </div>`).join("");
  $("#audit-meta").innerHTML = `<span class="mono">${esc(c.audit_table)}</span> · run <span class="mono">${esc(c.latest_run_id || "–")}</span> · checked by PySpark on Databricks against ODCS v3.1.0 contracts`;
  $("#audit-table").innerHTML = table([
    { key: "contract_id", label: "Table promise", render: (v) => `<span class="mono">${esc(v)}</span>` },
    { key: "contract_file", label: "File", render: (v) => `<span class="muted mono small">${esc(v)}</span>` },
    { key: "passed", label: "Result", render: (v) => (v ? '<span class="pill pill-ok">PASSED</span>' : '<span class="pill pill-bad">FAILED</span>') },
    { key: "checks_total", label: "Checks", render: (v, r) => `<div class="check-bar" title="${r.checks_total - r.checks_failed}/${r.checks_total} passed"><div style="width:${r.checks_total ? (100 * (r.checks_total - r.checks_failed)) / r.checks_total : 0}%"></div></div>` },
    { key: "checks_failed", label: "Failed", num: true },
    { key: "checks_warned", label: "Warnings", num: true },
    { key: "executed_at", label: "Executed", render: (v) => `<span class="small muted">${esc(v)}</span>` },
  ], c.latest, "No checks yet. Run the kowhai-verify-contracts job.");
}

const EXCEPTION_META = {};
function fillTriageOptions(q) {
  const opts = [];
  q.cold_chain_alerts.forEach((r) => opts.push({ id: r.reading_id, type: "COLD_CHAIN_ALERT", store: r.store_id, label: `${r.reading_id} · warm milk ${temp(r.milk_temp_c)} · ${r.store_id}`, disp: "DISCARD_MILK" }));
  q.quarantine_fridge_telemetry.forEach((r) => opts.push({ id: r.reading_id, type: "FRIDGE_READING", store: r.store_id, label: `${r.reading_id} · sensor glitch ${temp(r.milk_temp_c)} · ${r.store_id}`, disp: "RECALIBRATE_SENSOR" }));
  q.quarantine_orders.forEach((r) => opts.push({ id: r.order_id, type: "POS_ORDER", store: r.store_id, label: `${r.order_id} · ${r.quarantine_reason}`, disp: "CORRECT_AND_REPLAY" }));
  opts.forEach((o) => { EXCEPTION_META[o.id] = o; });
  const sel = $("#triage-exception");
  sel.innerHTML = opts.map((o) => `<option value="${esc(o.id)}">${esc(o.label)}</option>`).join("");
  const sync = () => { const m = EXCEPTION_META[sel.value]; if (m) $("#triage-disposition").value = m.disp; };
  sel.onchange = sync;
  sync();
}

async function loadTriage(freshId) {
  try {
    const t = await api("/api/triage");
    $("#triage-count").textContent = `${t.count} ${t.count === 1 ? "entry" : "entries"} · ${t.mode}`;
    $("#triage-list").innerHTML = t.items.length ? t.items.map((r) => `
      <li class="${r.triage_id === freshId ? "fresh" : ""}">
        <div class="t-head"><span class="mono">${esc(r.exception_id)}</span><span class="pill ${r.severity === "HIGH" || r.severity === "CRITICAL" ? "pill-alert" : "pill-info"}">${esc(r.severity)}</span></div>
        <div class="t-meta">${esc(r.disposition)} · ${esc(r.entity_type)} · ${esc(r.store_id || "–")} · ${esc(r.triaged_by)} · ${esc(r.triaged_at)}</div>
        ${r.operator_note ? `<div class="t-note">${esc(r.operator_note)}</div>` : ""}
      </li>`).join("") : '<p class="empty">Nothing logged yet.</p>';
  } catch (e) {
    toast(`Could not load triage log: ${e.message}`, true);
  }
}

async function submitTriage(ev) {
  ev.preventDefault();
  const form = ev.currentTarget;
  const data = Object.fromEntries(new FormData(form).entries());
  const meta = EXCEPTION_META[data.exception_id] || {};
  const payload = { ...data, entity_type: meta.type || "POS_ORDER", entity_id: data.exception_id, store_id: meta.store || null };
  const btn = $("button[type=submit]", form);
  btn.disabled = true;
  try {
    const res = await api("/api/triage", { method: "POST", body: JSON.stringify(payload) });
    toast(`Saved to the team log (${res.mode}): ${res.record.triage_id}`);
    form.operator_note.value = "";
    await loadTriage(res.record.triage_id);
  } catch (e) {
    toast(`Triage failed: ${e.message}`, true);
  } finally {
    btn.disabled = false;
  }
}

/* ------------------------------------------------------------------ genie */
async function askGenie(question) {
  const q = question.trim();
  if (q.length < 2) return;
  $("#genie-input").value = q;
  const box = $("#genie-answer");
  box.classList.remove("hidden");
  box.innerHTML = `<div class="card"><div class="thinking"><i></i><i></i><i></i></div> <span class="muted">Genie is looking it up…</span></div>`;
  try {
    const r = await api("/api/genie/ask", { method: "POST", body: JSON.stringify({ question: q }) });
    const cols = r.rows && r.rows.length ? Object.keys(r.rows[0]).map((k) => ({ key: k, label: k })) : [];
    box.innerHTML = `
      <div class="card">
        <div class="section-head"><h2>${esc(r.question)}</h2><span class="pill ${r.mode === "live" ? "pill-ok" : "pill-info"}">${r.mode === "live" ? "LIVE GENIE" : "DEMO GENIE"}</span></div>
        ${r.genie_fallback ? `<p class="muted small">Fallback: ${esc(r.genie_fallback)}</p>` : ""}
        <div class="answer-text" id="answer-text"></div>
      </div>
      ${r.generated_sql ? `<div class="card"><div class="pane-title">The SQL Genie wrote</div><pre class="code">${highlightSql(r.generated_sql).replace(/\b(SELECT|FROM|WHERE|GROUP BY|ORDER BY|MEASURE|AS|DESC|LIMIT)\b/g, '<span class="kw">$1</span>')}</pre></div>` : ""}
      ${cols.length ? `<div class="card"><div class="pane-title">Result</div>${table(cols, r.rows)}</div>` : ""}`;
    typeOut($("#answer-text"), r.answer);
  } catch (e) {
    box.innerHTML = `<div class="card"><p class="status-fail">Genie error: ${esc(e.message)}</p></div>`;
  }
}

function typeOut(el, text) {
  let i = 0;
  const words = String(text).split(/(\s+)/);
  const tick = () => {
    i += 2;
    el.textContent = words.slice(0, i).join("");
    if (i < words.length) setTimeout(tick, 28);
  };
  tick();
}

/* ------------------------------------------------------------------ glossary */
function initGlossary() {
  const drawer = $("#glossary"), scrim = $("#glossary-scrim"), opener = $("#glossary-open");
  const open = () => { drawer.hidden = false; scrim.hidden = false; $("#glossary-close").focus(); };
  const close = () => { drawer.hidden = true; scrim.hidden = true; opener.focus(); };
  opener.addEventListener("click", open);
  $("#glossary-close").addEventListener("click", close);
  scrim.addEventListener("click", close);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !drawer.hidden) close(); });
}

/* ------------------------------------------------------------------ boot */
document.addEventListener("DOMContentLoaded", () => {
  $$(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
  window.addEventListener("resize", moveIndicator);
  $("#triage-form").addEventListener("submit", submitTriage);
  $("#genie-form").addEventListener("submit", (e) => { e.preventDefault(); askGenie($("#genie-input").value); });
  $$("#genie-chips .prompt").forEach((b) => b.addEventListener("click", () => askGenie(b.textContent)));
  loadHealth();
  const hash = location.hash.slice(1);
  const initial = LEGACY_TABS[hash] || hash;
  showTab(loaders[initial] ? initial : "pulse");
  initGlossary();
  if (document.fonts) document.fonts.ready.then(moveIndicator);
});
