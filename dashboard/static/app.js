"use strict";
// Efficiency zones (eco = best, warn = transition, red = inefficient / limited).
// Engine G1.6 T-GDi: 132 kW @ 5500 rpm, 265 Nm @ 1500-4500 rpm. Zones are rule-of-thumb estimates.
const BARS = {
  "m-eng-rpm": { min: 0, max: 7000, ticks: 1000, marks: [6000],
    zones: [["low", 800, 1500], ["yellow", 1500, 2000], ["eco", 2000, 2800], ["orange", 2800, 3800], ["red", 3800, 7000]] },
  "m-eng-load": { min: 0, max: 100, ticks: 10,
    zones: [["low", 0, 45], ["yellow", 45, 70], ["eco", 70, 85], ["orange", 85, 90], ["red", 90, 100]] },
  "m-eng-kw": { min: 0, max: 140, ticks: 20, marks: [132],
    zones: [["low", 0, 15], ["yellow", 15, 30], ["eco", 30, 45], ["orange", 45, 65], ["red", 65, 140]] },
  "m-mot-rpm": { min: 0, max: 7000, ticks: 1000,
    zones: [["low", 0, 800], ["yellow", 800, 1500], ["eco", 1500, 4500], ["orange", 4500, 6000], ["red", 6000, 7000]] },
  "m-mot-kw": { min: -70, max: 70, ticks: 10, center: true, marks: [35],
    zones: [["low", -70, -35], ["yellow", -35, -25], ["eco", -25, -10], ["eco", 10, 35], ["orange", 35, 45], ["red", 45, 70]] },
};
// vertical mini bars: range + zones
const VBARS = {
  "vb-inst-mpg": { min: 0, max: 30, zones: [["red", 0, 10], ["orange", 10, 18], ["yellow", 18, 25], ["eco", 25, 1e9]] },
  "vb-gph": { min: 0, max: 4, zones: [["eco", 0, 1], ["yellow", 1, 2], ["orange", 2, 3], ["red", 3, 1e9]] },
  "vb-inst-mikwh": { min: 0, max: 8, zones: [["red", 0, 1.5], ["orange", 1.5, 2.5], ["yellow", 2.5, 4], ["eco", 4, 1e9]] },
  "vb-inst-kw": { min: -70, max: 70, center: true,
    zones: [["low", -1e9, -35], ["yellow", -35, -25], ["eco", -25, -10], ["eco", 10, 35], ["orange", 35, 45], ["red", 45, 1e9]] },
};
function setVbar(id, v, override) {
  const cfg = VBARS[id], f = $(id).querySelector(".vfill");
  if (override) { f.style.bottom = "0"; f.style.height = "100%"; f.style.background = override; return; }
  if (v == null || isNaN(v)) { f.style.height = "0"; return; }
  const c = Math.max(cfg.min, Math.min(cfg.max, v)), pct = (x) => (x - cfg.min) / (cfg.max - cfg.min) * 100;
  let color = cfg.center ? (v < 0 ? "var(--teal)" : "var(--blue)") : "var(--blue)";
  for (const [cls, a, b] of cfg.zones) if (v >= a && v < b) color = ZCOLOR[cls];
  f.style.background = color;
  if (cfg.center) { const z = pct(0), p = pct(c); f.style.bottom = Math.min(z, p) + "%"; f.style.height = Math.abs(p - z) + "%"; }
  else { f.style.bottom = "0"; f.style.height = pct(c) + "%"; }
}
const ZCOLOR = { eco: "var(--green)", warn: "var(--amber)", red: "var(--red)", low: "var(--blue)", yellow: "var(--yellow)", orange: "var(--orange)" };
const STALE_S = 6;

const $ = (id) => document.getElementById(id);
let data = null, page = "drive", ws = null;

function setupBars() {
  for (const [id, cfg] of Object.entries(BARS)) {
    const z = $(id).querySelector(".zones");
    const pct = (v) => ((v - cfg.min) / (cfg.max - cfg.min)) * 100;
    for (const [cls, a, b] of cfg.zones) {
      const d = document.createElement("div");
      d.className = cls;
      d.style.left = pct(a) + "%";
      d.style.width = (pct(b) - pct(a)) + "%";
      z.appendChild(d);
    }
    for (const v of cfg.marks || []) {
      const t = document.createElement("div");
      t.className = "mark";
      t.style.left = pct(v) + "%";
      z.appendChild(t);
    }
    for (let v = cfg.min + cfg.ticks; v < cfg.max; v += cfg.ticks) {
      const t = document.createElement("div");
      t.className = "tick";
      t.style.left = pct(v) + "%";
      z.appendChild(t);
    }
  }
}

function setBar(id, value, text, stale) {
  const cfg = BARS[id], el = $(id);
  const fill = el.querySelector(".fill"), val = el.querySelector(".val");
  val.textContent = text;
  val.classList.toggle("stale", !!stale);
  val.classList.toggle("nu", !/^[-+]?\d/.test(text));
  if (value == null || isNaN(value)) { fill.style.width = "0"; return; }
  const v = Math.max(cfg.min, Math.min(cfg.max, value));
  const pct = (x) => ((x - cfg.min) / (cfg.max - cfg.min)) * 100;
  let color = cfg.center ? (v < 0 ? "var(--teal)" : "var(--blue)") : "var(--blue)";
  for (const [cls, a, b] of cfg.zones) if (v >= a && v < b) color = ZCOLOR[cls];
  if (!cfg.center && v >= cfg.max) color = "var(--red)";
  fill.style.background = color;
  if (cfg.center) {
    const z = pct(0), p = pct(v);
    fill.style.left = Math.min(z, p) + "%";
    fill.style.width = Math.abs(p - z) + "%";
  } else {
    fill.style.left = "0";
    fill.style.width = pct(v) + "%";
  }
}

// value -> zone class for plain numbers
function zone(v, rules) {
  if (v == null || isNaN(v)) return null;
  for (const [cls, a, b] of rules) if (v >= a && v < b) return "z-" + cls;
  return null;
}
function chip(id, text, cls) { const c = $(id); c.textContent = text; c.className = "chip" + (cls ? " " + cls : ""); }

const fmt = (v, d = 0) => (v == null || isNaN(v) ? "--" : Number(v).toFixed(d));
const fmtInt = (v) => (v == null || isNaN(v) ? "--" : Math.round(v).toLocaleString("en-US"));

function age(...keys) {
  if (!data) return 999;
  return Math.max(...keys.map((k) => (data.age[k] ?? 999)));
}
function put(id, text, stale, extraClass) {
  const el = $(id);
  if (!el) return;
  el.textContent = text;
  el.classList.toggle("stale", !!stale);
  el.classList.toggle("nu", !/^[-+]?\d/.test(text));
  el.classList.remove("regen", "ev", "z-eco", "z-warn", "z-red");
  if (extraClass) el.classList.add(extraClass);
}

function renderDrive() {
  const s = data.sig, m = data.m;
  const stTcm = age("eng_rpm") > STALE_S, stBms = age("batt_v") > STALE_S;
  const on = m.engine_on;
  setBar("m-eng-rpm", s.eng_rpm, fmtInt(s.eng_rpm), stTcm);
  setBar("m-eng-load", on ? s.eng_load : 0, on ? fmt(s.eng_load) : "--", age("eng_load") > STALE_S);
  setBar("m-eng-kw", m.eng_kw, fmt(m.eng_kw), age("eng_torque_pct") > STALE_S);
  setBar("m-mot-rpm", s.mot_rpm, fmtInt(s.mot_rpm), stTcm);
  setBar("m-mot-kw", m.motor_kw_est, fmt(m.motor_kw_est), stBms);

  chip("c-gear", "挡位 " + (m.gear ?? "--"));
  chip("c-clutch", m.clutch == null ? "离合器 --" : m.clutch ? "离合器 接合" : "离合器 分离", m.clutch ? "on" : "");
  chip("c-torque", "扭矩 " + (on && m.eng_torque_nm != null ? fmt(m.eng_torque_nm) + " Nm" : "--"));
  const bst = m.boost_bar;
  chip("c-boost", "增压 " + (on && bst != null ? (bst >= 0 ? "+" : "") + bst.toFixed(2) + " bar" : "--"),
       on && bst != null && bst > 0.05 ? "warn" : "");
  const lam = s.lambda_cmd;
  chip("c-lambda", "λ " + (on && lam != null ? lam.toFixed(2) : "--"),
       !on || lam == null ? "" : lam < 0.88 ? "bad" : lam >= 0.98 && lam <= 1.02 ? "on" : "warn");
  if (on == null) chip("c-mode", "--");
  else if (!on) chip("c-mode", "纯电 EV", "ev");
  else if (m.clutch) chip("c-mode", "发动机驱动", "on");
  else chip("c-mode", "发动机运转（未接合）");
  const gen = { main: ["主电机发电", "on"], hsg: ["HSG 发电（推断）", "warn"], regen: ["动能回收", "ev"] }[m.gen_src];
  chip("c-gen", gen ? gen[0] : "发电 --", gen ? gen[1] : "");
  chip("c-sweet", "高效发电区", m.sweet ? "sweet" : "hide");

  // instant consumption
  if (m.engine_on === false) put("v-inst-mpg", "EV", false, "ev");
  else put("v-inst-mpg", m.inst_mpg == null ? "--" : m.inst_mpg > 99 ? "99+" : fmt(m.inst_mpg, 1), age("maf_gs") > STALE_S);
  put("v-gph", fmt(m.fuel_gph, 2), age("maf_gs") > STALE_S);
  if (m.batt_kw != null && m.batt_kw < -0.5) put("v-inst-mikwh", "回收", stBms, "regen");
  else put("v-inst-mikwh", m.inst_mi_kwh == null ? "--" : m.inst_mi_kwh > 20 ? "20+" : fmt(m.inst_mi_kwh, 1), stBms);
  put("v-inst-kw", fmt(m.batt_kw, 1), stBms, m.batt_kw < 0 ? "regen" : null);
  if (m.engine_on === false) setVbar("vb-inst-mpg", null, "var(--teal)"); else setVbar("vb-inst-mpg", m.inst_mpg);
  setVbar("vb-gph", m.fuel_gph);
  if (m.batt_kw != null && m.batt_kw < -0.5) setVbar("vb-inst-mikwh", null, "var(--green)"); else setVbar("vb-inst-mikwh", m.inst_mi_kwh);
  setVbar("vb-inst-kw", m.batt_kw);

  for (const w of ["30s", "5min"]) {
    const mpg = m["avg_mpg_" + w];
    put("a-mpg-" + w, m["ev_only_" + w] ? "EV" : mpg == null ? "--" : mpg > 99 ? "99+" : fmt(mpg, 1), false, m["ev_only_" + w] ? "ev" : null);
    const e = m["avg_mi_kwh_" + w];
    put("a-mikwh-" + w, e == null ? "--" : e > 20 ? "20+" : fmt(e, 1));
  }
  const t = m.trip || {};
  put("a-mpg-trip", t.mpg == null ? (t.mi > 0.05 ? "EV" : "--") : t.mpg > 99 ? "99+" : fmt(t.mpg, 1));
  put("a-mikwh-trip", t.mi_kwh == null ? "--" : t.mi_kwh > 20 ? "20+" : fmt(t.mi_kwh, 1));
  $("t-mi").textContent = fmt(t.mi, 1);
  $("t-ev").textContent = fmt(t.ev_pct);
  $("t-gal").textContent = fmt(t.gal, t.gal < 0.1 ? 3 : 2);
  $("t-kwh").textContent = fmt(t.kwh_out, t.kwh_out < 1 ? 2 : 1);
  $("t-regen").textContent = fmt(t.kwh_regen, 2);
  $("t-min").textContent = fmt(t.minutes);

  put("s-fuel", fmt(s.fuel_pct), age("fuel_pct") > 120);
  put("s-soc", fmt(s.soc, 1), stBms);
  put("s-v", fmt(s.batt_v, 1), stBms);
  put("s-a", fmt(s.batt_a, 1), stBms, zone(Math.abs(s.batt_a), [["red", 130, 1e9], ["warn", 100, 130]]) || (s.batt_a < 0 ? "regen" : null));
  put("s-kwh", fmt(m.batt_kwh_left, 1), stBms);
  put("s-delta", fmt(m.cell_delta_mv), stBms);

  const slow = 120;
  put("t-cool", fmt(s.coolant_t), age("coolant_t") > slow, zone(s.coolant_t, [["warn", -50, 65], ["eco", 80, 106], ["red", 106, 200]]));
  put("t-atf", fmt(s.atf_temp), stTcm);
  put("t-iat", fmt(s.intake_t), age("intake_t") > slow);
  put("t-batt", s.batt_tmax == null ? "--" : s.batt_tmin + "/" + s.batt_tmax, stBms,
      s.batt_tmax > 42 ? "z-red" : s.batt_tmin < 10 ? "z-warn" : s.batt_tmin >= 20 && s.batt_tmax <= 35 ? "z-eco" : null);
  put("t-inlet", fmt(s.batt_inlet_t), age("batt_inlet_t") > slow);
  put("t-cat", fmt(s.cat_t), age("cat_t") > slow);
  put("t-amb", fmt(s.ambient_t), age("ambient_t") > slow);
  put("t-12v", fmt(s.aux_v, 1), stBms);
}

function renderBattery() {
  const s = data.sig, m = data.m, st = age("batt_v") > STALE_S;
  put("b-soc", fmt(s.soc, 1), st);
  $("b-soc2").textContent = s.soc_disp != null ? "仪表显示 " + fmt(s.soc_disp, 1) + "%" : "%";
  put("b-soh", fmt(s.soh, 1));
  put("b-v", fmt(s.batt_v, 1), st);
  put("b-a", fmt(s.batt_a, 1), st, s.batt_a < 0 ? "regen" : null);
  put("b-kw", fmt(m.batt_kw, 1), st, m.batt_kw < 0 ? "regen" : null);
  put("b-kwh", fmt(m.batt_kwh_left, 1), st);
  put("b-cmax", fmt(s.cell_max_v, 2), st);
  $("b-cmaxn").textContent = s.cell_max_no != null ? "#" + s.cell_max_no + "  V" : "V";
  put("b-cmin", fmt(s.cell_min_v, 2), st);
  $("b-cminn").textContent = s.cell_min_no != null ? "#" + s.cell_min_no + "  V" : "V";
  put("b-delta", fmt(m.cell_delta_mv), st);
  put("b-t", s.batt_tmax == null ? "--" : s.batt_tmin + " / " + s.batt_tmax, st);
  $("b-mods").textContent = s.batt_mod_t ? "模块 " + s.batt_mod_t.join(" / ") + " °C" : "°C";
  put("b-inlet", fmt(s.batt_inlet_t));
  put("b-aux", fmt(s.aux_v, 1), st);
  put("l-chg", fmt(s.cum_chg_kwh, 0));
  put("l-dis", fmt(s.cum_dis_kwh, 0));
  put("l-ac", fmt(s.ac_charged_kwh, 0));
  put("l-cnt", fmt(s.charge_count));
  put("l-h", fmt(s.op_time_h, 0));
  put("l-lim", s.chg_limit_kw == null ? "--" : fmt(s.chg_limit_kw, 0) + " / " + fmt(s.dis_limit_kw, 0));

  const cells = [...(s.cells_1 || []), ...(s.cells_33 || []), ...(s.cells_65 || [])];
  const ch = $("cellchart");
  if (cells.length) {
    const lo = Math.min(...cells), hi = Math.max(...cells), span = Math.max(hi - lo, 0.02);
    if (ch.children.length !== cells.length) {
      ch.innerHTML = "";
      cells.forEach(() => { const d = document.createElement("div"); d.className = "c"; ch.appendChild(d); });
    }
    cells.forEach((v, i) => {
      const d = ch.children[i];
      d.style.height = (15 + 85 * (v - lo + 0.01) / (span + 0.01)) + "%";
      d.title = "#" + (i + 1) + "  " + v.toFixed(2) + " V";
      d.className = "c" + (v === hi ? " max" : v === lo ? " min" : "");
    });
    $("cells-info").textContent = `  ${cells.length} 节   ${lo.toFixed(2)}–${hi.toFixed(2)} V   压差 ${Math.round((hi - lo) * 1000)} mV`;
  } else {
    $("cells-info").textContent = "  读取中…（每节约 10 秒刷新一轮）";
  }
}

function kvs(el, rows) {
  el.innerHTML = rows.map(([k, v, u]) =>
    `<div class="kv"><span class="k">${k}</span><span class="v">${v}</span><span class="u">${u}</span></div>`).join("");
}

function renderVehicle() {
  const s = data.sig, m = data.m;
  kvs($("veh-temps"), [
    ["冷却液", fmt(s.coolant_t), "°C"], ["变速箱油*", fmt(s.atf_temp), "°C"],
    ["进气", fmt(s.intake_t), "°C"], ["环境", fmt(s.ambient_t), "°C"],
    ["催化器", fmt(s.cat_t), "°C"], ["电池进风", fmt(s.batt_inlet_t), "°C"],
    ["电池最低", fmt(s.batt_tmin), "°C"], ["电池最高", fmt(s.batt_tmax), "°C"],
  ]);
  for (const w of ["fl", "fr", "rl", "rr"]) $("w-" + w).textContent = fmt(s["wheel_" + w]);
  kvs($("veh-misc"), [
    ["车速", fmt(s.speed_kmh), "km/h"], ["油门", fmt(s.accel_pct), "%"],
    ["进气量", fmt(s.maf_gs, 1), "g/s"], ["当量比", fmt(s.lambda_cmd, 2), "λ"],
    ["负载率", fmt(s.eng_load), "%"], ["进气压力", fmt(s.map_kpa), "kPa"],
    ["增压", fmt(m.boost_bar, 2), "bar"], ["大气压", fmt(s.baro_kpa), "kPa"],
    ["发动机扭矩", fmt(m.eng_torque_nm), "Nm"], ["汽油", fmt(s.fuel_pct), "%"],
    ["12V (BMS)", fmt(s.aux_v, 1), "V"], ["ECU 电压", fmt(s.ecu_v, 1), "V"],
  ]);
}

function render() {
  if (!data) return;
  const ok = data.status === "ok";
  $("dot").classList.toggle("ok", ok);
  $("src").textContent = (data.src || "") + (ok ? "" : "  " + data.status);
  if (page === "drive") renderDrive();
  else if (page === "battery") renderBattery();
  else renderVehicle();
}

function connect() {
  ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  ws.onopen = () => ws.send(JSON.stringify({ page }));
  ws.onmessage = (e) => { data = JSON.parse(e.data); render(); };
  ws.onclose = () => { $("dot").classList.remove("ok"); $("src").textContent = "后台未连接，重试中…"; setTimeout(connect, 2000); };
}

document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => {
  page = b.dataset.page;
  document.querySelectorAll("nav button").forEach((x) => x.classList.toggle("on", x === b));
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("on", p.id === "page-" + page));
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({ page }));
  render();
}));
$("reset-trip").addEventListener("click", () => ws && ws.send(JSON.stringify({ cmd: "reset_trip" })));
$("fs").addEventListener("click", () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());

setupBars();
connect();
