let lastPricingResult = null;
let presetsCache = [];

function getPayload() {
  return {
    term_sheet: {
      bond_id: document.getElementById("bond_id").value.trim(),
      face_value: parseFloat(document.getElementById("face_value").value),
      issue_date: document.getElementById("issue_date").value,
      maturity_date: document.getElementById("maturity_date").value,
      coupon_rate: parseFloat(document.getElementById("coupon_rate").value) / 100.0,
      frequency: parseInt(document.getElementById("frequency").value, 10),
      day_count: document.getElementById("day_count").value,
      business_day_convention: document.getElementById("business_day_convention").value,
      calendar: document.getElementById("calendar").value,
      stub_type: document.getElementById("stub_type").value,
    },
    market_data: {
      settlement_date: document.getElementById("settlement_date").value,
      ytm: parseFloat(document.getElementById("ytm").value) / 100.0,
      benchmark_index_rate: 0.065,
    },
  };
}

function showError(msg) {
  const el = document.getElementById("error-banner");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function clearError() {
  document.getElementById("error-banner").classList.add("hidden");
}

async function runPricing() {
  clearError();
  const payload = getPayload();
  try {
    const res = await fetch("/api/price", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      showError(data.detail || "Pricing validation failed.");
      return;
    }
    lastPricingResult = data;
    renderPricing(data);
    await runElasticity(data);
  } catch (err) {
    showError("Network error: " + err.message);
  }
}

function renderPricing(data) {
  document.getElementById("m-clean").textContent = data.clean_price.toFixed(4);
  document.getElementById("m-dirty").textContent = data.dirty_price.toFixed(4);
  document.getElementById("m-accrued").textContent = data.accrued_interest.toFixed(4);
  document.getElementById("m-ytm").textContent = (data.ytm * 100).toFixed(3) + "%";
  document.getElementById("m-moddur").textContent = data.modified_duration.toFixed(4);
  document.getElementById("m-effdur").textContent = data.effective_duration.toFixed(4);
  document.getElementById("m-dv01").textContent = data.dv01.toFixed(5);
  document.getElementById("m-conv").textContent = data.convexity.toFixed(3);

  const parityEl = document.getElementById("parity-badge");
  parityEl.textContent = `Decimal Parity: ${data.parity_error.toExponential(2)}`;

  document.getElementById("cf-count").textContent = `${data.cash_flows.length} future periods`;

  const tbody = document.getElementById("cf-tbody");
  tbody.innerHTML = "";
  for (const cf of data.cash_flows) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${cf.period_index}</td>
      <td>${cf.accrual_start}</td>
      <td>${cf.accrual_end}</td>
      <td>${cf.payment_date}</td>
      <td>${cf.day_count_fraction.toFixed(6)}</td>
      <td>${(cf.coupon_rate * 100).toFixed(2)}%</td>
      <td>${cf.coupon_amount.toFixed(4)}</td>
      <td>${cf.principal_amount.toFixed(4)}</td>
      <td>${cf.total_cash_flow.toFixed(4)}</td>
      <td>${cf.discount_factor.toFixed(6)}</td>
      <td>${cf.present_value.toFixed(4)}</td>
    `;
    tbody.appendChild(tr);
  }

  renderCashFlowChart(data.cash_flows);
}

function renderCashFlowChart(flows) {
  const svg = document.getElementById("cf-chart");
  svg.innerHTML = "";
  if (!flows.length) return;

  const W = 600, H = 240, padL = 44, padR = 16, padT = 16, padB = 30;
  const maxVal = Math.max(...flows.map((f) => f.total_cash_flow)) * 1.1;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const barW = Math.max(4, Math.min(28, (plotW / flows.length) * 0.65));
  const step = plotW / flows.length;

  // Baseline
  svg.innerHTML += `<line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="#D1D5DB" stroke-width="1"/>`;

  flows.forEach((f, idx) => {
    const x = padL + idx * step + (step - barW) / 2;
    const hTotal = (f.total_cash_flow / maxVal) * plotH;
    const hPv = (f.present_value / maxVal) * plotH;

    svg.innerHTML += `<rect x="${x}" y="${H - padB - hTotal}" width="${barW}" height="${hTotal}" fill="#14213D" opacity="0.85"><title>${f.payment_date}: CF ${f.total_cash_flow.toFixed(2)}</title></rect>`;
    svg.innerHTML += `<rect x="${x + barW * 0.2}" y="${H - padB - hPv}" width="${barW * 0.6}" height="${hPv}" fill="#1B4332"><title>${f.payment_date}: PV ${f.present_value.toFixed(2)}</title></rect>`;
  });

  svg.innerHTML += `<text x="${padL}" y="${padT + 8}" font-size="10" fill="#6B7280">${maxVal.toFixed(1)}</text>`;
  svg.innerHTML += `<text x="${padL}" y="${H - 10}" font-size="10" fill="#6B7280">${flows[0].payment_date}</text>`;
  svg.innerHTML += `<text x="${W - padR - 65}" y="${H - 10}" font-size="10" fill="#6B7280">${flows[flows.length - 1].payment_date}</text>`;
}

async function runElasticity(pricingData) {
  const payload = {
    reference_price: pricingData.clean_price,
    reference_demand: parseFloat(document.getElementById("reference_demand").value),
    elasticity_coeff: parseFloat(document.getElementById("elasticity_coeff").value),
    modified_duration: pricingData.modified_duration,
    target_supply: parseFloat(document.getElementById("target_supply").value),
  };
  const res = await fetch("/api/elasticity", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) return;
  const ped = await res.json();
  document.getElementById("clearing-badge").textContent = `Clearing Price: ${ped.clearing_price.toFixed(4)}`;
  document.getElementById("ped-summary").innerHTML = `
    <span>Yield Semi-Elasticity: <strong>+${ped.yield_semi_elasticity.toFixed(2)}%</strong> / 100bps</span>
    <span>Oversubscription: <strong>${ped.oversubscription_ratio.toFixed(2)}x</strong></span>
  `;
  renderElasticityChart(ped);
}

function renderElasticityChart(ped) {
  const svg = document.getElementById("ped-chart");
  svg.innerHTML = "";
  const pts = ped.curve;
  if (!pts.length) return;

  const W = 600, H = 220, padL = 48, padR = 16, padT = 16, padB = 28;
  const minP = pts[0].price, maxP = pts[pts.length - 1].price;
  const maxQ = Math.max(...pts.map((p) => p.demand)) * 1.08;
  const plotW = W - padL - padR, plotH = H - padT - padB;

  const sx = (p) => padL + ((p - minP) / (maxP - minP || 1)) * plotW;
  const sy = (q) => H - padB - (q / (maxQ || 1)) * plotH;

  const pathD = pts.map((pt, i) => `${i === 0 ? "M" : "L"}${sx(pt.price).toFixed(1)},${sy(pt.demand).toFixed(1)}`).join(" ");
  svg.innerHTML += `<path d="${pathD}" fill="none" stroke="#14213D" stroke-width="2.5"/>`;

  // Target supply line
  const supplyVal = ped.demand_at_reference / ped.oversubscription_ratio;
  const supplyY = sy(supplyVal);
  svg.innerHTML += `<line x1="${padL}" y1="${supplyY}" x2="${W - padR}" y2="${supplyY}" stroke="#1B4332" stroke-dasharray="4 4" stroke-width="1.5"/>`;
  svg.innerHTML += `<text x="${padL + 6}" y="${supplyY - 5}" font-size="10" fill="#1B4332">Target Supply (${supplyVal.toFixed(0)})</text>`;
  svg.innerHTML += `<text x="${padL}" y="${H - 8}" font-size="10" fill="#6B7280">P: ${minP.toFixed(2)}</text>`;
  svg.innerHTML += `<text x="${W - padR - 55}" y="${H - 8}" font-size="10" fill="#6B7280">P: ${maxP.toFixed(2)}</text>`;
}

async function runCompare() {
  const base = getPayload();
  const shockBps = parseFloat(document.getElementById("shock_bps").value) || 0;
  const shocked = JSON.parse(JSON.stringify(base));
  shocked.market_data.ytm += shockBps / 10000.0;

  const res = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ base, shocked }),
  });
  if (!res.ok) return;
  const cmp = await res.json();
  document.getElementById("compare-panel").classList.remove("hidden");
  document.getElementById("compare-tbody").innerHTML = `
    <tr><td>Clean Price</td><td>${cmp.base.clean_price.toFixed(4)}</td><td>${cmp.shocked.clean_price.toFixed(4)}</td><td>${cmp.delta_clean_price.toFixed(4)}</td></tr>
    <tr><td>Dirty Price</td><td>${cmp.base.dirty_price.toFixed(4)}</td><td>${cmp.shocked.dirty_price.toFixed(4)}</td><td>${cmp.delta_dirty_price.toFixed(4)}</td></tr>
    <tr><td>YTM (%)</td><td>${(cmp.base.ytm * 100).toFixed(3)}%</td><td>${(cmp.shocked.ytm * 100).toFixed(3)}%</td><td>${cmp.delta_ytm_bps.toFixed(1)} bps</td></tr>
    <tr><td>DV01</td><td>${cmp.base.dv01.toFixed(5)}</td><td>${cmp.shocked.dv01.toFixed(5)}</td><td>${cmp.delta_dv01.toFixed(5)}</td></tr>
  `;
}

function exportCsv() {
  if (!lastPricingResult) return;
  const headers = ["Period", "AccrualStart", "AccrualEnd", "PaymentDate", "DCF", "Rate", "Coupon", "Principal", "TotalCF", "DF", "PV"];
  const rows = lastPricingResult.cash_flows.map((c) => [
    c.period_index, c.accrual_start, c.accrual_end, c.payment_date,
    c.day_count_fraction, c.coupon_rate, c.coupon_amount, c.principal_amount,
    c.total_cash_flow, c.discount_factor, c.present_value,
  ].join(","));
  const blob = new Blob([[headers.join(","), ...rows].join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${lastPricingResult.bond_id}_cashflows.csv`;
  a.click();
}

async function loadPresets() {
  const res = await fetch("/api/presets");
  presetsCache = await res.json();
  const sel = document.getElementById("preset-select");
  presetsCache.forEach((p, idx) => {
    const opt = document.createElement("option");
    opt.value = idx;
    opt.textContent = p.name;
    sel.appendChild(opt);
  });
}

document.getElementById("preset-select").addEventListener("change", (e) => {
  const idx = e.target.value;
  if (idx === "") return;
  const p = presetsCache[idx];
  document.getElementById("bond_id").value = p.term_sheet.bond_id;
  document.getElementById("face_value").value = p.term_sheet.face_value;
  document.getElementById("issue_date").value = p.term_sheet.issue_date;
  document.getElementById("maturity_date").value = p.term_sheet.maturity_date;
  document.getElementById("coupon_rate").value = (p.term_sheet.coupon_rate * 100).toFixed(2);
  document.getElementById("frequency").value = p.term_sheet.frequency;
  document.getElementById("day_count").value = p.term_sheet.day_count;
  document.getElementById("business_day_convention").value = p.term_sheet.business_day_convention;
  document.getElementById("calendar").value = p.term_sheet.calendar;
  document.getElementById("stub_type").value = p.term_sheet.stub_type;
  document.getElementById("settlement_date").value = p.market_data.settlement_date;
  document.getElementById("ytm").value = (p.market_data.ytm * 100).toFixed(2);
  runPricing();
});

document.getElementById("pricing-form").addEventListener("submit", (e) => {
  e.preventDefault();
  runPricing();
});
document.getElementById("btn-compare").addEventListener("click", runCompare);
document.getElementById("btn-export-csv").addEventListener("click", exportCsv);

loadPresets().then(runPricing);
