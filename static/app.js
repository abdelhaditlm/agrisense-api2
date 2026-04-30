/* ═══════════════════════════════════════════════════════
   AgriSense — app.js
   Gestion des onglets, appels API Flask, rendu des résultats
═══════════════════════════════════════════════════════ */

// ── État global ──────────────────────────────────────────
let CROPS        = [];
let selectedCrop = null;    // onglet saisie
let recCrop      = null;    // onglet recommandations
let whatifCrop   = null;    // onglet simulateur
let compareMode  = false;   // true = comparer toutes les cultures

// ── Init ─────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", async () => {
  await loadCrops();
  initTabs();
  initToggle();
});

async function loadCrops() {
  try {
    const res  = await fetch("/api/crops");
    const data = await res.json();
    CROPS = data.crops;

    renderCropPills("crop-pills",       (c) => { selectedCrop = c; },  () => selectedCrop);
    renderCropPills("rec-crop-pills",   (c) => { recCrop = c; },       () => recCrop);
    renderCropPills("whatif-crop-pills",(c) => { whatifCrop = c; },    () => whatifCrop);
  } catch(e) {
    console.error("Impossible de charger les cultures", e);
  }
}

function renderCropPills(containerId, onSelect, getSelected) {
  const container = document.getElementById(containerId);
  if (!container) return;
  container.innerHTML = "";
  CROPS.forEach(crop => {
    const btn = document.createElement("button");
    btn.className   = "crop-pill";
    btn.textContent = crop;
    btn.onclick = () => {
      onSelect(crop);
      container.querySelectorAll(".crop-pill").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
    };
    container.appendChild(btn);
  });
}

// ── Tabs ─────────────────────────────────────────────────
function initTabs() {
  document.querySelectorAll(".nav-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      document.querySelectorAll(".tab-content").forEach(tc => {
        tc.classList.remove("active");
        tc.classList.add("hidden");
      });
      const target = document.getElementById("tab-" + tab);
      if (target) { target.classList.remove("hidden"); target.classList.add("active"); }
    });
  });
}

// ── Toggle culture spécifique / comparateur ──────────────
function initToggle() {
  document.getElementById("btn-specific").addEventListener("click", () => {
    compareMode = false;
    document.getElementById("btn-specific").classList.add("active");
    document.getElementById("btn-compare").classList.remove("active");
    document.getElementById("crop-selector").style.display = "block";
  });
  document.getElementById("btn-compare").addEventListener("click", () => {
    compareMode = true;
    document.getElementById("btn-compare").classList.add("active");
    document.getElementById("btn-specific").classList.remove("active");
    document.getElementById("crop-selector").style.display = "none";
  });
}

// ── Collecte des inputs ───────────────────────────────────
function collectInputs() {
  const fields = [
    "N","P","K","Soil_pH","Soil_Moisture","Organic_Carbon",
    "Temperature","Humidity","Rainfall","Sunlight_Hours",
    "Wind_Speed","Fertilizer_Used","Pesticide_Used"
  ];
  const inputs = {};
  for (const f of fields) {
    const el = document.getElementById("f-" + f);
    if (!el || el.value === "") {
      alert(`Champ manquant : ${f}. Veuillez remplir tous les champs.`);
      return null;
    }
    inputs[f] = parseFloat(el.value);
  }
  inputs["Soil_Type"]      = document.getElementById("f-Soil_Type").value;
  inputs["Irrigation_Type"] = document.getElementById("f-Irrigation_Type").value;
  return inputs;
}

// ── Loader ────────────────────────────────────────────────
function showLoader(msg = "Calcul en cours...") {
  document.getElementById("loader-msg").textContent = msg;
  document.getElementById("loader").classList.remove("hidden");
}
function hideLoader() {
  document.getElementById("loader").classList.add("hidden");
}

// ── POST helper ───────────────────────────────────────────
async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  return res.json();
}

// ════════════════════════════════════════════════════════
// PRÉDICTION SIMPLE
// ════════════════════════════════════════════════════════
async function runPrediction() {
  const inputs = collectInputs();
  if (!inputs) return;

  if (!compareMode && !selectedCrop) {
    alert("Veuillez sélectionner une culture ou choisir 'Comparer toutes'.");
    return;
  }

  if (compareMode) {
    // Redirige vers onglet comparateur
    document.querySelector('[data-tab="comparateur"]').click();
    await runCompare(inputs);
    return;
  }

  showLoader("Prédiction en cours...");
  try {
    const resp = await postJSON("/api/predict", { crop_name: selectedCrop, inputs });
    hideLoader();
    if (resp.status !== "ok") { alert("Erreur : " + resp.message); return; }
    renderSingleResult(resp.data);
  } catch(e) {
    hideLoader();
    alert("Erreur de connexion au serveur.");
  }
}

function renderSingleResult(data) {
  document.getElementById("res-yield").textContent  = data.yield_ton_ha;
  document.getElementById("res-crop").textContent   = data.crop;
  document.getElementById("res-index").textContent  = data.yield_index;
  document.getElementById("res-r2").textContent     = data.r2_model;
  document.getElementById("result-single").classList.remove("hidden");
  document.getElementById("result-single").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// ════════════════════════════════════════════════════════
// COMPARATEUR
// ════════════════════════════════════════════════════════
async function runCompare(inputsArg) {
  const inputs = inputsArg || collectInputs();
  if (!inputs) return;

  showLoader("Comparaison des 6 cultures...");
  try {
    const resp = await postJSON("/api/predict", { inputs });
    hideLoader();
    if (resp.status !== "ok") { alert("Erreur : " + resp.message); return; }
    renderCompare(resp.data);
  } catch(e) {
    hideLoader();
    alert("Erreur de connexion au serveur.");
  }
}

function renderCompare(results) {
  const container = document.getElementById("compare-results");
  container.classList.remove("hidden");
  container.innerHTML = "";
  const maxYield = results[0]?.yield_ton_ha || 1;

  results.forEach(r => {
    const pct = Math.round((r.yield_ton_ha / maxYield) * 100);
    const card = document.createElement("div");
    card.className = `compare-card ${r.rank === 1 ? "rank-1" : ""}`;
    card.innerHTML = `
      <div class="compare-rank">${r.rank}</div>
      <div class="compare-crop-name">${r.crop}</div>
      <div class="compare-yield">${r.yield_ton_ha}<span class="compare-unit"> t/ha</span></div>
      <div class="compare-bar-wrap">
        <div class="compare-bar" style="width:${pct}%"></div>
      </div>
      <div style="font-size:0.72rem;color:var(--text3);margin-top:0.4rem">R²=${r.r2_model}</div>
    `;
    container.appendChild(card);
  });
}

// ════════════════════════════════════════════════════════
// RECOMMANDATIONS
// ════════════════════════════════════════════════════════
async function runRecommend() {
  const inputs = collectInputs();
  if (!inputs) { alert("Remplissez d'abord les champs dans l'onglet 'Saisie parcelle'."); return; }
  if (!recCrop) { alert("Veuillez sélectionner une culture."); return; }

  showLoader("Analyse SHAP en cours...");
  try {
    const resp = await postJSON("/api/recommend", { crop_name: recCrop, inputs });
    hideLoader();
    if (resp.status !== "ok") { alert("Erreur : " + resp.message); return; }
    renderRecommendations(resp.data);
  } catch(e) {
    hideLoader();
    alert("Erreur de connexion au serveur.");
  }
}

function renderRecommendations(data) {
  const container = document.getElementById("rec-results");
  container.classList.remove("hidden");

  const perfClass = data.performance.includes("sous") ? "perf-low"
                  : data.performance.includes("dessus") ? "perf-good"
                  : "perf-mid";

  let html = `
    <div class="rec-header">
      <div>
        <strong style="font-family:'Syne',sans-serif;font-size:1.1rem">${data.crop}</strong>
        &nbsp;—&nbsp;
        <span style="color:var(--text2)">${data.yield_ton_ha} t/ha</span>
        <span style="color:var(--text3);font-size:0.82rem"> (moy. culture : ${data.mean_yield_ton_ha} t/ha)</span>
      </div>
      <span class="rec-perf ${perfClass}">${data.performance}</span>
    </div>
  `;

  if (!data.shap_available) {
    html += `<p style="color:var(--text2);font-size:0.9rem">⚠️ SHAP non disponible — prédiction seule affichée.</p>`;
  } else {
    // Pénalités
    html += `<div class="rec-section-title">⚠️ Facteurs qui pénalisent votre rendement</div>`;
    data.top_penalties.forEach(item => {
      html += `
        <div class="rec-item penalty">
          <div>
            <div class="rec-feature-name">${item.label}</div>
            <div style="font-size:0.78rem;color:var(--text3)">${item.value} ${item.unit} — statut : ${item.status}</div>
          </div>
          <div class="rec-shap shap-neg">${item.shap > 0 ? "+" : ""}${item.shap}</div>
          <div class="rec-message">${item.message}</div>
        </div>`;
    });

    // Forces
    html += `<div class="rec-section-title" style="margin-top:1.5rem">✅ Points forts de votre parcelle</div>`;
    data.top_strengths.forEach(item => {
      html += `
        <div class="rec-item strength">
          <div>
            <div class="rec-feature-name">${item.label}</div>
            <div style="font-size:0.78rem;color:var(--text3)">${item.value} ${item.unit} — statut : ${item.status}</div>
          </div>
          <div class="rec-shap shap-pos">+${item.shap}</div>
          <div class="rec-message">${item.message}</div>
        </div>`;
    });
  }

  container.innerHTML = html;
  container.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// ════════════════════════════════════════════════════════
// SIMULATEUR WHAT-IF
// ════════════════════════════════════════════════════════
function addWiRow() {
  const container = document.getElementById("whatif-mods");
  const row = document.createElement("div");
  row.className = "whatif-row";
  row.innerHTML = `
    <select class="wi-select">
      <option value="N">Azote N (kg/ha)</option>
      <option value="P">Phosphore P (kg/ha)</option>
      <option value="K">Potassium K (kg/ha)</option>
      <option value="Fertilizer_Used">Fertilisant (kg/ha)</option>
      <option value="Rainfall">Pluviométrie (mm)</option>
      <option value="Soil_pH">pH du sol</option>
      <option value="Soil_Moisture">Humidité sol (%)</option>
      <option value="Temperature">Température (°C)</option>
      <option value="Organic_Carbon">Carbone organique (%)</option>
    </select>
    <span class="wi-arrow">→</span>
    <input type="number" class="wi-val" placeholder="Nouvelle valeur"/>
    <button class="wi-remove" onclick="removeWiRow(this)">✕</button>
  `;
  container.appendChild(row);
}

function removeWiRow(btn) {
  const rows = document.querySelectorAll("#whatif-mods .whatif-row");
  if (rows.length > 1) btn.closest(".whatif-row").remove();
}

async function runWhatif() {
  const inputs = collectInputs();
  if (!inputs) { alert("Remplissez d'abord les champs dans l'onglet 'Saisie parcelle'."); return; }
  if (!whatifCrop) { alert("Veuillez sélectionner une culture."); return; }

  // Collecte des modifications
  const modifications = {};
  document.querySelectorAll("#whatif-mods .whatif-row").forEach(row => {
    const key = row.querySelector(".wi-select").value;
    const val = row.querySelector(".wi-val").value;
    if (key && val !== "") modifications[key] = parseFloat(val);
  });

  if (Object.keys(modifications).length === 0) {
    alert("Ajoutez au moins une modification à simuler.");
    return;
  }

  showLoader("Simulation en cours...");
  try {
    const resp = await postJSON("/api/whatif", {
      crop_name: whatifCrop, inputs, modifications
    });
    hideLoader();
    if (resp.status !== "ok") { alert("Erreur : " + resp.message); return; }
    renderWhatif(resp.data);
  } catch(e) {
    hideLoader();
    alert("Erreur de connexion au serveur.");
  }
}

function renderWhatif(data) {
  const container = document.getElementById("whatif-results");
  container.classList.remove("hidden");

  const deltaClass = data.delta_ton_ha > 0 ? "delta-pos" : data.delta_ton_ha < 0 ? "delta-neg" : "";
  const deltaSign  = data.delta_ton_ha > 0 ? "+" : "";

  container.innerHTML = `
    <div class="whatif-result-box">
      <div style="font-family:'Syne',sans-serif;font-size:0.9rem;font-weight:700;
                  color:var(--text);margin-bottom:1rem">${data.crop}</div>
      <div class="whatif-numbers">
        <div class="wi-block">
          <div class="wi-label">Rendement actuel</div>
          <div class="wi-num baseline">${data.baseline.yield_ton_ha}</div>
          <div style="font-size:0.72rem;color:var(--text3)">t/ha</div>
        </div>
        <div class="wi-arrow-big">→</div>
        <div class="wi-block">
          <div class="wi-label">Rendement simulé</div>
          <div class="wi-num simulated">${data.simulated.yield_ton_ha}</div>
          <div style="font-size:0.72rem;color:var(--text3)">t/ha</div>
        </div>
        <div class="wi-block">
          <div class="wi-label">Gain estimé</div>
          <div class="wi-num ${deltaClass}">${deltaSign}${data.delta_ton_ha}</div>
          <div style="font-size:0.72rem;color:var(--text3)">${deltaSign}${data.delta_pct}%</div>
        </div>
      </div>
      <div class="wi-interpretation">${data.interpretation}</div>
    </div>
  `;
  container.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
