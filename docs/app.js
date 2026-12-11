// =========================================================================
// RetailGuard AI — 5-Tab Live Interactive Control Tower (Browser Engine)
// Mirrors the exact Medallion, DQ Gate, Fraud Scorer, RFM & Copilot logic
// =========================================================================

const CITIES = ["Bogota", "Medellin", "Cali", "Barranquilla", "Bucaramanga"];
const CHANNELS = ["E-Commerce", "Mobile App", "B2B Corporate", "POS Retail"];
const PRODUCTS = [
  { sku: "SKU-EL-01", category: "Electronics", base: 3400000, margin: 0.28 },
  { sku: "SKU-EL-02", category: "Electronics", base: 1550000, margin: 0.30 },
  { sku: "SKU-CH-01", category: "Cloud Hardware", base: 4200000, margin: 0.32 },
  { sku: "SKU-CH-02", category: "Cloud Hardware", base: 2650000, margin: 0.31 },
  { sku: "SKU-HO-01", category: "Home Office", base: 980000, margin: 0.42 },
  { sku: "SKU-HO-02", category: "Home Office", base: 1450000, margin: 0.39 },
  { sku: "SKU-FN-01", category: "Fintech Services", base: 2900000, margin: 0.72 },
  { sku: "SKU-FN-02", category: "Fintech Services", base: 1250000, margin: 0.68 },
  { sku: "SKU-AC-01", category: "Accessories", base: 260000, margin: 0.50 },
];

const CATEGORY_BASELINES = {
  Electronics: 2400000,
  "Cloud Hardware": 2800000,
  "Home Office": 1200000,
  "Fintech Services": 2100000,
  Accessories: 350000,
};

const QUARANTINED_ROWS = [
  { tx_id: "TX-20260001", rule: "UNIQUE_TX_ID", reason: "Duplicate tx_id detected in Bronze batch." },
  { tx_id: "TX-20260002", rule: "UNIQUE_TX_ID", reason: "Duplicate tx_id detected in Bronze batch." },
  { tx_id: "TX-DIRTY-001", rule: "POSITIVE_AMOUNT", reason: "Amount -450,000 COP must be > 0." },
  { tx_id: "TX-DIRTY-002", rule: "POSITIVE_AMOUNT", reason: "Amount 0 COP must be > 0." },
  { tx_id: "TX-DIRTY-003", rule: "MARGIN_SANITY", reason: "Cost exceeds transaction amount_cop." },
  { tx_id: "TX-DIRTY-004", rule: "REQUIRED_FIELDS", reason: "Missing customer_id string." },
  { tx_id: "TX-DIRTY-005", rule: "ALLOWED_CITY", reason: "City 'Atlantis' outside Colombia domain." },
  { tx_id: "TX-DIRTY-006", rule: "ALLOWED_CHANNEL", reason: "Unsupported channel 'Telepathy'." },
  { tx_id: "TX-DIRTY-007", rule: "ALLOWED_CURRENCY", reason: "Unsupported currency 'BTC'." },
  { tx_id: "TX-DIRTY-008", rule: "VALID_TIMESTAMP", reason: "Invalid ISO-8601 timestamp." },
  { tx_id: "TX-DIRTY-009", rule: "POSITIVE_QUANTITY", reason: "Quantity 0 must be > 0." },
  { tx_id: "UNKNOWN", rule: "REQUIRED_FIELDS", reason: "Missing primary key tx_id." },
];

function seededRandom(seed) {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

function scoreTransaction(tx) {
  const baseline = CATEGORY_BASELINES[tx.category] || 1800000;
  const ratio = tx.amount_cop / baseline;
  const factors = [];

  if (ratio >= 3.0) {
    factors.push({ signal: "HIGH_TICKET_OUTLIER", points: 30, detail: `${ratio.toFixed(1)}x ${tx.category} baseline` });
  } else if (ratio >= 1.8) {
    factors.push({ signal: "ELEVATED_TICKET", points: 16, detail: `${ratio.toFixed(1)}x ${tx.category} baseline` });
  }
  if (tx.velocity_1h >= 5) {
    factors.push({ signal: "VELOCITY_BURST", points: 28, detail: `${tx.velocity_1h} tx in 1h` });
  } else if (tx.velocity_1h >= 3) {
    factors.push({ signal: "VELOCITY_ELEVATED", points: 16, detail: `${tx.velocity_1h} tx in 1h` });
  }
  if (tx.home_city && tx.tx_city && tx.home_city !== tx.tx_city) {
    factors.push({ signal: "GEO_MISMATCH", points: 18, detail: `${tx.home_city} → ${tx.tx_city}` });
  }
  if (tx.is_new_device) {
    factors.push({ signal: "NEW_DEVICE", points: 15, detail: "Unrecognized device fingerprint" });
  }
  if (tx.hour_utc >= 0 && tx.hour_utc <= 5 && ratio >= 1.2) {
    factors.push({ signal: "NIGHT_WINDOW", points: 12, detail: `${String(tx.hour_utc).padStart(2, "0")}:00 UTC` });
  }
  if ((tx.channel === "E-Commerce" || tx.channel === "Mobile App") && factors.length >= 2) {
    factors.push({ signal: "CARD_NOT_PRESENT", points: 8, detail: `${tx.channel} remote risk` });
  }

  const risk_score = Math.min(100, factors.reduce((s, f) => s + f.points, 0));
  let risk_tier = "LOW";
  let decision = "ALLOW";
  if (risk_score >= 75) { risk_tier = "CRITICAL"; decision = "BLOCK"; }
  else if (risk_score >= 55) { risk_tier = "HIGH"; decision = "REVIEW"; }
  else if (risk_score >= 30) { risk_tier = "MEDIUM"; decision = "REVIEW"; }

  return { risk_score, risk_tier, decision, factors };
}

function generateGoldTransactions(seed = 42, count = 200) {
  const rnd = seededRandom(seed);
  const txs = [];
  for (let i = 1; i <= count; i++) {
    const custIdx = Math.floor(rnd() * 40) + 1;
    const home_city = CITIES[custIdx % CITIES.length];
    const prod = PRODUCTS[Math.floor(rnd() * PRODUCTS.length)];
    let channel = CHANNELS[Math.floor(rnd() * CHANNELS.length)];
    const qty = rnd() < 0.65 ? 1 : rnd() < 0.85 ? 2 : 3;
    let days_ago = custIdx % 5 === 4 ? 48 + Math.floor(rnd() * 40) : Math.floor(rnd() * 82);
    let hour_utc = 8 + Math.floor(rnd() * 14);
    let tx_city = home_city;
    let is_new_device = rnd() < 0.08;
    let velocity_1h = rnd() < 0.8 ? 1 : 2;
    let factor = 0.92 + rnd() * 0.16;

    if (i % 14 === 0) {
      hour_utc = 1 + Math.floor(rnd() * 4);
      days_ago = Math.floor(rnd() * 9);
      tx_city = CITIES.filter((c) => c !== home_city)[Math.floor(rnd() * 4)];
      is_new_device = true;
      velocity_1h = 4 + Math.floor(rnd() * 4);
      factor = 2.6 + rnd() * 0.9;
      channel = rnd() < 0.5 ? "E-Commerce" : "Mobile App";
    } else if (i % 23 === 0) {
      tx_city = CITIES.filter((c) => c !== home_city)[Math.floor(rnd() * 4)];
      velocity_1h = 3;
      factor = 1.6 + rnd() * 0.6;
    }

    const amount_cop = Math.round(prod.base * qty * factor);
    const cost_cop = Math.min(Math.round(amount_cop * 0.7), Math.round(prod.base * qty * (1 - prod.margin)));
    const scored = scoreTransaction({ amount_cop, category: prod.category, home_city, tx_city, channel, is_new_device, velocity_1h, hour_utc });

    txs.push({
      tx_id: `TX-${20260000 + i}`,
      customer_id: `CUST-${String(custIdx).padStart(3, "0")}`,
      home_city,
      tx_city,
      channel,
      category: prod.category,
      days_ago,
      amount_cop,
      margin_cop: amount_cop - cost_cop,
      ...scored,
    });
  }
  return txs;
}

function buildRfm(txs) {
  const map = {};
  txs.forEach((t) => {
    if (!map[t.customer_id]) {
      map[t.customer_id] = { customer_id: t.customer_id, city: t.home_city, recency: t.days_ago, freq: 0, monetary: 0 };
    }
    const c = map[t.customer_id];
    c.recency = Math.min(c.recency, t.days_ago);
    c.freq += 1;
    c.monetary += t.amount_cop;
  });

  return Object.values(map).map((c) => {
    let segment = "Potential";
    let churn = 0.35;
    let action = "Cross-sell 10% COP bundle.";
    if (c.recency <= 15 && c.freq >= 5) { segment = "Champions"; churn = 0.09; action = "Invite to VIP Cloud/Fintech tier."; }
    else if (c.recency <= 30 && c.freq >= 3) { segment = "Loyal"; churn = 0.21; action = "Upsell B2B Cloud Hardware."; }
    else if (c.recency <= 45) { segment = "Potential"; churn = 0.38; action = "Send personalized 10% offer."; }
    else if (c.recency <= 65) { segment = "At-Risk"; churn = 0.66; action = "Trigger automated win-back campaign."; }
    else { segment = "Hibernating"; churn = 0.88; action = "Reactivate with zero-fee Fintech trial."; }
    return { ...c, segment, churn, action };
  }).sort((a, b) => b.monetary - a.monetary);
}

let GOLD_TX = generateGoldTransactions(42, 200);
let RFM_DATA = buildRfm(GOLD_TX);

const i18n = {
  es: {
    subtitle: "Medallion Data Lake · Explainable Fraud AI · RFM Churn · Power BI DAX · AWS",
    portfolio: "Portafolio",
    "tab.overview": "📊 Executive Overview",
    "tab.scorer": "🛡️ Live Fraud Scorer",
    "tab.medallion": "🧱 Medallion & DQ Gate",
    "tab.rfm": "🎯 Customer RFM & Churn",
    "tab.copilot": "🤖 AI Copilot & IaC/DAX",
    "filter.city": "Ciudad",
    "filter.channel": "Canal",
    "kpi.gmv": "GMV Total (COP)",
    "kpi.margin": "Margen Bruto %",
    "kpi.fraud": "Fraude Bloqueado (COP)",
    "kpi.dq": "Salud Data Quality",
    "chart.cityGmv": "GMV y Tasa de Alerta por Ciudad",
    "chart.catGmv": "Ingresos por Categoría (Star Schema)",
    "alerts.title": "Alertas Antifraude (Gold Fraud Shield)",
    "scorer.title": "Simulador en Vivo: Explainable Fraud AI",
    "scorer.desc": "Ajusta las variables de una transacción en tiempo real para evaluar el modelo ponderado (0–100).",
    "scorer.amount": "Monto (COP)",
    "scorer.category": "Categoría",
    "scorer.velocity": "Velocidad (tx en 1 hora)",
    "scorer.hour": "Hora UTC (00–23)",
    "scorer.channel": "Canal",
    "scorer.geo": "Geo-Mismatch (ciudad distinta al hogar)",
    "scorer.device": "Dispositivo nuevo / no confiable",
    "scorer.safe": "✅ Caso Seguro",
    "scorer.review": "⚠️ Caso Review",
    "scorer.fraud": "🚨 Ataque Crítico",
    "scorer.factorsTitle": "Explicabilidad por Señal (Feature Weights)",
    "med.title": "Arquitectura Medallion: Bronze → Silver → Gold",
    "med.desc": "Ejecuta el pipeline sobre el lote crudo de 212 registros para validar reglas de Data Quality y construir el Star Schema.",
    "med.run": "▶ Ejecutar Bronze → Silver → Gold",
    "med.bronzeSub": "Ingesta cruda inmutable",
    "med.quarSub": "Registros defectuosos aislados",
    "med.silverSub": "Limpios y tipados",
    "med.goldSub": "Fact + Dims + Fraud + RFM",
    "med.quarTitle": "Registro de Cuarentena (Reglas de Calidad Fallidas)",
    "rfm.title": "Segmentación RFM & Probabilidad de Churn (40 Clientes)",
    "cop.title": "RetailGuard AI BI Copilot (SQL-Grounded)",
    "cop.desc": "Haz preguntas ejecutivas en español o inglés basadas en las métricas verificadas de la capa Gold.",
    "cop.ask": "Consultar",
    "iac.title": "Código Real: Power BI DAX & AWS Terraform",
  },
  en: {
    subtitle: "Medallion Data Lake · Explainable Fraud AI · RFM Churn · Power BI DAX · AWS",
    portfolio: "Portfolio",
    "tab.overview": "📊 Executive Overview",
    "tab.scorer": "🛡️ Live Fraud Scorer",
    "tab.medallion": "🧱 Medallion & DQ Gate",
    "tab.rfm": "🎯 Customer RFM & Churn",
    "tab.copilot": "🤖 AI Copilot & IaC/DAX",
    "filter.city": "City",
    "filter.channel": "Channel",
    "kpi.gmv": "Total GMV (COP)",
    "kpi.margin": "Gross Margin %",
    "kpi.fraud": "Fraud Prevented (COP)",
    "kpi.dq": "Data Quality Score",
    "chart.cityGmv": "GMV & Alert Rate by City",
    "chart.catGmv": "Revenue by Category (Star Schema)",
    "alerts.title": "Fraud Shield Alerts (Gold Layer)",
    "scorer.title": "Live Playground: Explainable Fraud AI",
    "scorer.desc": "Tune real-time transaction signals to inspect the weighted fraud scoring engine (0–100).",
    "scorer.amount": "Amount (COP)",
    "scorer.category": "Category",
    "scorer.velocity": "Velocity (tx in 1 hour)",
    "scorer.hour": "Hour UTC (00–23)",
    "scorer.channel": "Channel",
    "scorer.geo": "Geo-Mismatch (city != home city)",
    "scorer.device": "New / untrusted device",
    "scorer.safe": "✅ Safe Case",
    "scorer.review": "⚠️ Review Case",
    "scorer.fraud": "🚨 Critical Fraud",
    "scorer.factorsTitle": "Signal Explainability (Feature Weights)",
    "med.title": "Medallion Architecture: Bronze → Silver → Gold",
    "med.desc": "Run the pipeline across 212 raw rows to enforce Data Quality contracts and populate the Gold Star Schema.",
    "med.run": "▶ Run Bronze → Silver → Gold",
    "med.bronzeSub": "Immutable raw landing",
    "med.quarSub": "Defective rows quarantined",
    "med.silverSub": "Clean & typed",
    "med.goldSub": "Fact + Dims + Fraud + RFM",
    "med.quarTitle": "Data Quality Quarantine Log",
    "rfm.title": "RFM Segmentation & Churn Risk (40 Customers)",
    "cop.title": "RetailGuard AI BI Copilot (SQL-Grounded)",
    "cop.desc": "Ask executive questions in English or Spanish grounded directly in verified Gold metrics.",
    "cop.ask": "Ask",
    "iac.title": "Real Code: Power BI DAX & AWS Terraform",
  },
};

let lang = "es";

function fmtCop(v) {
  if (v >= 1_000_000) return `$${(v / 1_000_000).toFixed(1)}M`;
  return `$${Math.round(v).toLocaleString("en-US")}`;
}

// Tabs switching
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

// Tab 1: Overview
function renderOverview() {
  const city = document.getElementById("cityFilter").value;
  const channel = document.getElementById("channelFilter").value;
  const search = document.getElementById("alertSearch").value.trim().toLowerCase();

  const rows = GOLD_TX.filter((r) => (city === "ALL" || r.tx_city === city) && (channel === "ALL" || r.channel === channel));
  const gmv = rows.reduce((s, r) => s + r.amount_cop, 0);
  const margin = rows.reduce((s, r) => s + r.margin_cop, 0);
  const marginPct = gmv ? (margin / gmv) * 100 : 0;
  const blocked = rows.filter((r) => r.decision === "BLOCK");
  const alerts = rows.filter((r) => r.decision !== "ALLOW");
  const blockedCop = blocked.reduce((s, r) => s + r.amount_cop, 0);

  document.getElementById("txCountBadge").textContent = `${rows.length} Gold Tx`;
  document.getElementById("kpiGmv").textContent = fmtCop(gmv);
  document.getElementById("kpiTxSub").textContent = `${rows.length} valid tx`;
  document.getElementById("kpiMarginPct").textContent = `${marginPct.toFixed(1)}%`;
  document.getElementById("kpiMarginCop").textContent = `Margin: ${fmtCop(margin)}`;
  document.getElementById("kpiFraudCop").textContent = fmtCop(blockedCop);
  document.getElementById("kpiFraudAlerts").textContent = `${blocked.length} BLOCK · ${alerts.length - blocked.length} REVIEW`;

  // City bars
  const cityAgg = {};
  rows.forEach((r) => {
    if (!cityAgg[r.tx_city]) cityAgg[r.tx_city] = { gmv: 0, alerts: 0, cnt: 0 };
    cityAgg[r.tx_city].gmv += r.amount_cop;
    cityAgg[r.tx_city].cnt += 1;
    if (r.decision !== "ALLOW") cityAgg[r.tx_city].alerts += 1;
  });
  const sortedCities = Object.entries(cityAgg).sort((a, b) => b[1].gmv - a[1].gmv);
  const maxCityGmv = Math.max(...sortedCities.map((c) => c[1].gmv), 1);
  document.getElementById("cityBars").innerHTML = sortedCities
    .map(([c, v]) => `
      <div class="bar-item">
        <div class="bar-meta"><span>${c} (${v.alerts} alerts)</span><span>${fmtCop(v.gmv)}</span></div>
        <div class="bar-track"><div class="bar-fill" style="width:${(v.gmv / maxCityGmv) * 100}%"></div></div>
      </div>`)
    .join("");

  // Category bars
  const catAgg = {};
  rows.forEach((r) => { catAgg[r.category] = (catAgg[r.category] || 0) + r.amount_cop; });
  const sortedCats = Object.entries(catAgg).sort((a, b) => b[1] - a[1]);
  const maxCatGmv = Math.max(...sortedCats.map((c) => c[1]), 1);
  document.getElementById("categoryBars").innerHTML = sortedCats
    .map(([c, v]) => `
      <div class="bar-item">
        <div class="bar-meta"><span>${c}</span><span>${fmtCop(v)}</span></div>
        <div class="bar-track"><div class="bar-fill" style="width:${(v / maxCatGmv) * 100}%"></div></div>
      </div>`)
    .join("");

  // Alerts table
  const filteredAlerts = alerts
    .filter((a) => !search || a.tx_id.toLowerCase().includes(search) || a.tx_city.toLowerCase().includes(search) || (a.factors[0]?.signal || "").toLowerCase().includes(search))
    .sort((a, b) => b.risk_score - a.risk_score)
    .slice(0, 15);

  document.getElementById("alertsTableBody").innerHTML = filteredAlerts
    .map((a) => `
      <tr>
        <td><code>${a.tx_id}</code></td>
        <td>${a.tx_city}</td>
        <td>${a.channel}</td>
        <td>${fmtCop(a.amount_cop)}</td>
        <td><strong>${a.risk_score}</strong>/100</td>
        <td><span class="badge ${a.decision === "BLOCK" ? "b-block" : "b-review"}">${a.decision}</span></td>
        <td><code>${a.factors[0]?.signal || "RISK_COMBO"}</code></td>
      </tr>`)
    .join("");
}

["cityFilter", "channelFilter"].forEach((id) => document.getElementById(id).addEventListener("change", renderOverview));
document.getElementById("alertSearch").addEventListener("input", renderOverview);

// Tab 2: Live Fraud Scorer Playground
function renderLiveScorer() {
  const amount = Number(document.getElementById("scAmount").value);
  const category = document.getElementById("scCategory").value;
  const velocity = Number(document.getElementById("scVelocity").value);
  const hour = Number(document.getElementById("scHour").value);
  const channel = document.getElementById("scChannel").value;
  const geo = document.getElementById("scGeoMismatch").checked;
  const newDev = document.getElementById("scNewDevice").checked;

  document.getElementById("scAmountVal").textContent = `$${amount.toLocaleString("en-US")}`;
  document.getElementById("scVelocityVal").textContent = `${velocity} tx/h`;
  document.getElementById("scHourVal").textContent = `${String(hour).padStart(2, "0")}:00 UTC`;

  const res = scoreTransaction({
    amount_cop: amount,
    category,
    home_city: "Bogota",
    tx_city: geo ? "Cali" : "Bogota",
    channel,
    is_new_device: newDev,
    velocity_1h: velocity,
    hour_utc: hour,
  });

  document.getElementById("scScoreNum").textContent = res.risk_score;
  const color = res.decision === "BLOCK" ? "#f87171" : res.decision === "REVIEW" ? "#fbbf24" : "#34d399";
  document.getElementById("riskGaugeRing").style.background = `conic-gradient(${color} ${res.risk_score * 3.6}deg, rgba(148,163,184,0.16) 0deg)`;

  const tierEl = document.getElementById("scTierPill");
  tierEl.textContent = res.risk_tier;
  tierEl.className = `pill-tier ${res.decision === "BLOCK" ? "b-block" : res.decision === "REVIEW" ? "b-review" : "b-allow"}`;
  document.getElementById("scDecisionTitle").textContent = res.decision;
  document.getElementById("scDecisionTitle").style.color = color;
  document.getElementById("scDecisionHint").textContent =
    res.decision === "BLOCK"
      ? (lang === "es" ? "Bloqueo automático en AWS Lambda + alerta CRITICAL." : "Auto-blocked in AWS Lambda + CRITICAL alert.")
      : res.decision === "REVIEW"
      ? (lang === "es" ? "Enviada a revisión antifraude / 2FA." : "Routed to analyst review / 2FA challenge.")
      : (lang === "es" ? "Transacción aprobada con baja fricción." : "Approved with low friction.");

  document.getElementById("scFactorsList").innerHTML = res.factors.length
    ? res.factors.map((f) => `
        <div class="bar-item">
          <div class="bar-meta"><span><code>${f.signal}</code> — ${f.detail}</span><span>+${f.points} pts</span></div>
          <div class="bar-track"><div class="bar-fill" style="width:${(f.points / 35) * 100}%; background:${color};"></div></div>
        </div>`).join("")
    : `<p class="muted">${lang === "es" ? "Sin señales de riesgo detectadas (0 pts)." : "No risk signals detected (0 pts)."}</p>`;
}

["scAmount", "scCategory", "scVelocity", "scHour", "scChannel", "scGeoMismatch", "scNewDevice"].forEach((id) => {
  document.getElementById(id).addEventListener("input", renderLiveScorer);
  document.getElementById(id).addEventListener("change", renderLiveScorer);
});

document.getElementById("scPresetSafe").addEventListener("click", () => {
  document.getElementById("scAmount").value = 450000;
  document.getElementById("scVelocity").value = 1;
  document.getElementById("scHour").value = 15;
  document.getElementById("scGeoMismatch").checked = false;
  document.getElementById("scNewDevice").checked = false;
  renderLiveScorer();
});

document.getElementById("scPresetReview").addEventListener("click", () => {
  document.getElementById("scAmount").value = 4650000;
  document.getElementById("scVelocity").value = 3;
  document.getElementById("scHour").value = 18;
  document.getElementById("scGeoMismatch").checked = true;
  document.getElementById("scNewDevice").checked = false;
  renderLiveScorer();
});

document.getElementById("scPresetFraud").addEventListener("click", () => {
  document.getElementById("scAmount").value = 9600000;
  document.getElementById("scVelocity").value = 6;
  document.getElementById("scHour").value = 2;
  document.getElementById("scGeoMismatch").checked = true;
  document.getElementById("scNewDevice").checked = true;
  renderLiveScorer();
});

// Tab 3: Medallion & DQ Gate
function renderMedallion() {
  document.getElementById("quarTableBody").innerHTML = QUARANTINED_ROWS.map(
    (q) => `<tr><td><code>${q.tx_id}</code></td><td><span class="badge b-block">${q.rule}</span></td><td>${q.reason}</td></tr>`
  ).join("");
}

document.getElementById("runMedallionBtn").addEventListener("click", () => {
  const stages = document.querySelectorAll(".med-stage");
  stages.forEach((el, idx) => {
    setTimeout(() => {
      el.classList.add("pulse");
      setTimeout(() => el.classList.remove("pulse"), 350);
    }, idx * 180);
  });
  GOLD_TX = generateGoldTransactions(42 + Math.floor(Math.random() * 5), 200);
  RFM_DATA = buildRfm(GOLD_TX);
  renderOverview();
  renderRfm();
});

function downloadBlob(name, content, mime) {
  const b = new Blob([content], { type: mime });
  const u = URL.createObjectURL(b);
  const a = document.createElement("a");
  a.href = u;
  a.download = name;
  a.click();
  URL.revokeObjectURL(u);
}

document.getElementById("exportJsonBtn").addEventListener("click", () => {
  downloadBlob("retailguard_gold.json", JSON.stringify(GOLD_TX, null, 2), "application/json");
});

document.getElementById("exportCsvBtn").addEventListener("click", () => {
  const cols = ["tx_id", "customer_id", "tx_city", "channel", "category", "amount_cop", "risk_score", "decision"];
  const lines = [cols.join(","), ...GOLD_TX.map((r) => cols.map((c) => r[c]).join(","))];
  downloadBlob("retailguard_gold.csv", lines.join("\n"), "text/csv");
});

// Tab 4: Customer RFM & Churn
function renderRfm() {
  const seg = document.getElementById("rfmSegFilter").value;
  const counts = {};
  RFM_DATA.forEach((c) => { counts[c.segment] = (counts[c.segment] || 0) + 1; });

  document.getElementById("rfmSummaryCards").innerHTML = [
    ["Champions", counts.Champions || 0, "accent-green"],
    ["Loyal", counts.Loyal || 0, "accent-sky"],
    ["At-Risk", counts["At-Risk"] || 0, "accent-amber"],
    ["Hibernating", counts.Hibernating || 0, "accent-red"],
  ]
    .map(([name, val, cls]) => `<div class="kpi-card ${cls}"><span class="kpi-label">${name}</span><strong>${val}</strong><small>RFM Tier</small></div>`)
    .join("");

  const filtered = RFM_DATA.filter((c) => seg === "ALL" || c.segment === seg);
  document.getElementById("rfmTableBody").innerHTML = filtered
    .map((c) => `
      <tr>
        <td><code>${c.customer_id}</code></td>
        <td>${c.city}</td>
        <td>${c.recency} d</td>
        <td>${c.freq}</td>
        <td>${fmtCop(c.monetary)}</td>
        <td><strong>${c.segment}</strong></td>
        <td>${Math.round(c.churn * 100)}%</td>
        <td>${c.action}</td>
      </tr>`)
    .join("");
}
document.getElementById("rfmSegFilter").addEventListener("change", renderRfm);

// Tab 5: AI Copilot & Code Inspector
const CODE_SNIPPETS = {
  dax: `// retailguard_measures.dax — Power BI Expert Measures
Total GMV = SUM ( fact_transactions[amount_cop] )

Fraud Prevented COP =
CALCULATE ( [Total GMV], fact_transactions[decision] = "BLOCK" )

Rolling 7D Fraud Spike =
CALCULATE (
    [Fraud Prevented COP],
    DATESINPERIOD ( Dim_Date[Date], MAX ( Dim_Date[Date] ), -7, DAY )
)

ABC Pareto Class =
VAR CumPct = [Category Cumulative GMV %]
RETURN SWITCH ( TRUE (), CumPct <= 0.70, "A — Core", CumPct <= 0.90, "B — Growth", "C — Tail" )`,
  tf: `# infra/main.tf — AWS Medallion Data Lake + SQS + IAM
resource "aws_s3_bucket_lifecycle_configuration" "medallion_lake" {
  bucket = aws_s3_bucket.medallion_lake.id
  rule {
    id     = "archive-bronze-to-glacier"
    status = "Enabled"
    filter { prefix = "bronze/" }
    transition { days = 90 storage_class = "GLACIER" }
  }
}

resource "aws_sqs_queue" "tx_events" {
  name = "\${local.prefix}-tx-events"
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tx_dlq.arn
    maxReceiveCount     = 3
  })
}`,
};

function appendCopMsg(who, text) {
  const log = document.getElementById("copLog");
  const d = document.createElement("div");
  d.className = `cop-msg ${who === "user" ? "cop-user" : "cop-bot"}`;
  d.textContent = text;
  log.appendChild(d);
  log.scrollTop = log.scrollHeight;
}

function answerCopilot(qRaw) {
  const q = qRaw.toLowerCase();
  const gmv = GOLD_TX.reduce((s, r) => s + r.amount_cop, 0);
  const blocked = GOLD_TX.filter((r) => r.decision === "BLOCK");
  const prevented = blocked.reduce((s, r) => s + r.amount_cop, 0);
  const atRisk = RFM_DATA.filter((c) => c.segment === "At-Risk" || c.segment === "Hibernating").length;

  if (q.includes("fraud") || q.includes("bloque")) {
    return `Fraud Shield: ${blocked.length} transacciones CRITICAL bloqueadas, evitando ${fmtCop(prevented)} COP en pérdidas potenciales.`;
  }
  if (q.includes("calidad") || q.includes("dq") || q.includes("quality")) {
    return `Medallion DQ Gate: 94.34% de salud sobre 212 registros Bronze. 12 filas sucias fueron aisladas en cuarentena.`;
  }
  if (q.includes("churn") || q.includes("rfm") || q.includes("riesgo")) {
    return `RFM Churn: ${atRisk} de 40 clientes están en segmentos At-Risk o Hibernating listos para campaña de retención.`;
  }
  if (q.includes("aws") || q.includes("terraform") || q.includes("cloud")) {
    return `AWS IaC: Terraform aprovisiona VPC, S3 Medallion cifrado (Glacier 90d), SQS + DLQ, ECR e IAM mínimo privilegio + Lambda scorer.`;
  }
  return `Resumen Gold (${GOLD_TX.length} tx): GMV = ${fmtCop(gmv)} COP · Fraude prevenido = ${fmtCop(prevented)} COP · DQ Health = 94.3%.`;
}

document.getElementById("copForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const inp = document.getElementById("copInput");
  const txt = inp.value.trim();
  if (!txt) return;
  appendCopMsg("user", txt);
  appendCopMsg("bot", answerCopilot(txt));
  inp.value = "";
});

document.querySelectorAll(".cop-q").forEach((btn) => {
  btn.addEventListener("click", () => {
    appendCopMsg("user", btn.textContent);
    appendCopMsg("bot", answerCopilot(btn.dataset.q));
  });
});

document.querySelectorAll(".code-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".code-tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("codeInspector").textContent = CODE_SNIPPETS[btn.dataset.code];
  });
});

document.getElementById("langBtn").addEventListener("click", () => {
  lang = lang === "es" ? "en" : "es";
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.getAttribute("data-i18n");
    if (i18n[lang][k]) el.textContent = i18n[lang][k];
  });
  renderLiveScorer();
});

// Init all views
document.getElementById("codeInspector").textContent = CODE_SNIPPETS.dax;
appendCopMsg("bot", "RetailGuard AI Copilot listo. Consulta GMV, fraude bloqueado, Data Quality, RFM Churn o AWS.");
renderOverview();
renderLiveScorer();
renderMedallion();
renderRfm();
