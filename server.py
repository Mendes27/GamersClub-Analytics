"""
server.py — GC Analytics
Rode: python server.py
"""

from flask import Flask, jsonify, request, Response
from scipy import stats as scipy_stats
import pandas as pd
import numpy as np
import json
import warnings

warnings.filterwarnings("ignore")
app = Flask(__name__)


@app.after_request
def cors(r):
    r.headers["Access-Control-Allow-Origin"]  = "*"
    r.headers["Access-Control-Allow-Headers"] = "Content-Type"
    r.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return r


@app.route("/ping")
def ping():
    return jsonify({"ok": True})


@app.route("/dashboard")
def dashboard():
    html = app.config.get("HTML", "<h1>Clique em 'Analisar' na extensão primeiro.</h1>")
    return Response(html, mimetype="text/html")


@app.route("/analyze", methods=["POST", "OPTIONS"])
def analyze():
    if request.method == "OPTIONS":
        return jsonify({}), 200

    raw = request.get_json(force=True).get("matches", [])
    if not raw:
        return jsonify({"error": "Nenhuma partida recebida"}), 400

    df    = processar(raw)
    dados = analisar(df)
    app.config["HTML"] = gerar_html(dados)

    print(f"\n  ✅ {dados['total']} partidas processadas!")
    print(f"  🌐 http://localhost:5001/dashboard\n")

    return jsonify({"url": "http://localhost:5001/dashboard", "total": dados["total"]})


def processar(raw):
    linhas = []
    for p in raw:
        kills  = int(p.get("nb_kill", 0))
        deaths = max(int(p.get("death", 1)), 1)
        hs     = int(p.get("nb_headshot", 0))
        sA     = int(p.get("score_a", 0))
        sB     = int(p.get("score_b", 0))

        if sA + sB == 0:
            continue

        vitoria = (p.get("room_a_vitoria") == "1") if sA > sB else sB > sA

        linhas.append({
            "data":    p.get("created_at", ""),
            "mapa":    p.get("map_name", "").lower().replace("de_", ""),
            "kills":   kills,
            "assists": int(p.get("assist", 0)),
            "deaths":  deaths,
            "kdr":     round(kills / deaths, 3),
            "hs_pct":  round(hs / max(kills, 1) * 100, 1),
            "rp":      int(p.get("diference", 0)),
            "rating":  int(p.get("rating_final", 0)),
            "sA":      sA,
            "sB":      sB,
            "vitoria": vitoria,
        })

    df = pd.DataFrame(linhas)
    df["data_dt"] = pd.to_datetime(df["data"], format="%d/%m/%Y %H:%M", errors="coerce")
    return df


def analisar(df):
    total = len(df)
    wins  = int(df["vitoria"].sum())

    desc = {}
    for col in ["kills", "deaths", "assists", "kdr", "rp", "hs_pct"]:
        if col not in df.columns:
            continue
        s = df[col]
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        desc[col] = {
            "mean": round(s.mean(),     2), "std":  round(s.std(),      2),
            "min":  round(s.min(),      2), "max":  round(s.max(),      2),
            "Q1":   round(q1,           2), "med":  round(s.median(),   2),
            "Q3":   round(q3,           2), "IQR":  round(q3 - q1,      2),
            "skew": round(s.skew(),     2), "kurt": round(s.kurtosis(), 2),
        }

    corr_cols = [c for c in ["kills", "deaths", "assists", "kdr", "rp", "hs_pct"] if c in df.columns]
    corr = df[corr_cols].corr(method="pearson").round(3).to_dict()

    por_mapa = {}
    for mapa, g in df.groupby("mapa"):
        if len(g) < 3:
            continue
        outros = df[df["mapa"] != mapa]["kdr"].tolist()
        _, p_val = scipy_stats.mannwhitneyu(g["kdr"].tolist(), outros, alternative="two-sided") if len(outros) > 3 else (0, 1.0)
        por_mapa[mapa] = {
            "n":         len(g),
            "wins":      int(g["vitoria"].sum()),
            "wr":        round(g["vitoria"].mean() * 100, 1),
            "kdr":       round(g["kdr"].mean(),    3),
            "kdr_std":   round(g["kdr"].std(),     3),
            "kdr_med":   round(g["kdr"].median(),  3),
            "kills_med": round(g["kills"].mean(),  1),
            "hs_pct":    round(g["hs_pct"].mean(), 1),
            "rp":        int(g["rp"].sum()),
            "p_val":     round(p_val, 4),
            "destaque":  bool(p_val < 0.05 and g["kdr"].mean() > df["kdr"].mean()),
        }

    por_mapa = dict(sorted(por_mapa.items(), key=lambda x: -x[1]["n"]))

    if por_mapa:
        scores      = {m: v["kdr"] * 0.5 + v["wr"] / 100 * 0.5 for m, v in por_mapa.items()}
        melhor_mapa = max(scores, key=scores.get)
        pior_mapa   = min(scores, key=scores.get)
    else:
        melhor_mapa = pior_mapa = "—"

    serie = df.iloc[::-1].reset_index(drop=True).copy()
    serie["rp_acum"]  = serie["rp"].cumsum()
    serie["kdr_mm10"] = serie["kdr"].rolling(10, min_periods=1).mean().round(3)
    serie["wr_mm10"]  = serie["vitoria"].rolling(10, min_periods=1).mean().round(3)

    x = np.arange(len(serie))
    slope, _, r_val, p_val, _ = scipy_stats.linregress(x, serie["rating"])
    tendencia = {
        "slope":     round(float(slope), 3),
        "r2":        round(float(r_val ** 2), 3),
        "crescendo": bool(slope > 0),
        "label":     f"{'📈 Crescendo' if slope > 0 else '📉 Caindo'} ({slope:+.2f} rating/partida · R²={r_val**2:.3f})"
    }

    return {
        "total":       total,
        "wins":        wins,
        "losses":      total - wins,
        "wr":          round(wins / total * 100, 1),
        "rp_total":    int(df["rp"].sum()),
        "rating":      int(df.iloc[0]["rating"]),
        "avg_kills":   round(df["kills"].mean(),  1),
        "avg_kdr":     round(df["kdr"].mean(),    3),
        "avg_assists": round(df["assists"].mean(), 1),
        "avg_hs_pct":  round(df["hs_pct"].mean(), 1),
        "melhor_mapa": melhor_mapa,
        "pior_mapa":   pior_mapa,
        "desc":        desc,
        "corr":        corr,
        "por_mapa":    por_mapa,
        "tendencia":   tendencia,
        "serie":       serie[["data", "rp", "rating", "kdr", "vitoria", "rp_acum", "kdr_mm10", "wr_mm10"]].to_dict(orient="records"),
        "matches":     df[["data", "mapa", "kills", "assists", "deaths", "kdr", "hs_pct", "rp", "rating", "sA", "sB", "vitoria"]].to_dict(orient="records"),
    }


def gerar_html(D):
    data_js = json.dumps(D, ensure_ascii=False, default=str)
    return """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GC Analytics</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root {
  --bg:#07090f; --bg2:#0e1118; --bg3:#141824; --bg4:#1a2030;
  --bd:rgba(255,255,255,.06); --bd2:rgba(255,255,255,.12);
  --tx:#e2e8f5; --mu:#7a85a3; --mu2:#4a5270;
  --ac:#f04a24; --wn:#10b981; --wn2:rgba(16,185,129,.12);
  --ls:#f43f5e; --ls2:rgba(244,63,94,.12);
  --gd:#f59e0b; --bl:#3b82f6; --pu:#8b5cf6;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: var(--bg); color: var(--tx); font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; line-height: 1.5; }
nav { position: sticky; top: 0; z-index: 100; background: rgba(7,9,15,.92); backdrop-filter: blur(20px); border-bottom: 1px solid var(--bd); padding: 0 32px; height: 56px; display: flex; align-items: center; gap: 2px; }
.logo { font-size: 16px; font-weight: 700; margin-right: 24px; letter-spacing: -.3px; }
.logo span { color: var(--ac); }
.logo sub { font-size: 9px; color: var(--mu); font-weight: 400; letter-spacing: .5px; text-transform: uppercase; margin-left: 4px; }
.tab { padding: 7px 14px; font-size: 11px; font-weight: 500; color: var(--mu); cursor: pointer; border-radius: 7px; border: none; background: none; text-transform: uppercase; letter-spacing: .5px; transition: all .15s; }
.tab:hover { color: var(--tx); background: var(--bg3); }
.tab.on { color: var(--tx); background: var(--bg4); box-shadow: inset 0 1px 0 rgba(255,255,255,.08); }
.nav-tag { margin-left: auto; font-size: 10px; color: var(--mu2); border: 1px solid var(--bd); padding: 3px 10px; border-radius: 20px; }
.pg { display: none; padding: 28px 32px; max-width: 1400px; margin: 0 auto; }
.pg.on { display: block; }
.g { display: grid; gap: 14px; margin-bottom: 16px; }
.g2 { grid-template-columns: 1fr 1fr; }
.g3 { grid-template-columns: 1fr 1fr 1fr; }
.g8 { grid-template-columns: repeat(8, 1fr); }
.g-auto { grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); }
.c { background: var(--bg2); border: 1px solid var(--bd); border-radius: 12px; padding: 18px 20px; position: relative; overflow: hidden; }
.c::before { content: ''; position: absolute; inset: 0; background: linear-gradient(135deg, rgba(255,255,255,.02) 0%, transparent 60%); pointer-events: none; }
.ct { font-size: 10px; font-weight: 600; color: var(--mu); text-transform: uppercase; letter-spacing: .9px; margin-bottom: 14px; display: flex; align-items: center; gap: 6px; }
.ct-dot { width: 4px; height: 4px; border-radius: 50%; background: var(--ac); flex-shrink: 0; }
.sv { font-size: 32px; font-weight: 700; letter-spacing: -1.5px; line-height: 1; margin-bottom: 4px; }
.sl { font-size: 10px; color: var(--mu); text-transform: uppercase; letter-spacing: .8px; margin-bottom: 8px; font-weight: 500; }
.ss { font-size: 11px; color: var(--mu); margin-top: 6px; }
.ac{color:var(--ac)} .wn{color:var(--wn)} .ls{color:var(--ls)} .gd{color:var(--gd)} .bl{color:var(--bl)} .pu{color:var(--pu)} .mu{color:var(--mu)}
.sec { margin-bottom: 24px; }
.sec-hdr { display: flex; align-items: baseline; gap: 10px; margin-bottom: 12px; padding-bottom: 8px; border-bottom: 1px solid var(--bd); }
.sec-title { font-size: 13px; font-weight: 600; }
.sec-sub { font-size: 11px; color: var(--mu); }
.sec-badge { font-size: 9px; color: var(--mu); border: 1px solid var(--bd); padding: 2px 8px; border-radius: 20px; margin-left: auto; letter-spacing: .4px; text-transform: uppercase; }
.hi-card { background: linear-gradient(135deg, var(--bg3), var(--bg2)); border: 1px solid var(--bd2); border-radius: 14px; padding: 20px 24px; }
.hi-label { font-size: 10px; color: var(--mu); text-transform: uppercase; letter-spacing: .8px; margin-bottom: 6px; }
.hi-val { font-size: 22px; font-weight: 700; letter-spacing: -.5px; margin-bottom: 4px; }
.hi-desc { font-size: 11px; color: var(--mu); line-height: 1.6; }
.tw { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 12px; }
th { font-size: 10px; color: var(--mu); text-transform: uppercase; letter-spacing: .6px; padding: 8px 12px; border-bottom: 1px solid var(--bd); text-align: left; white-space: nowrap; font-weight: 500; }
td { padding: 9px 12px; border-bottom: 1px solid var(--bd); white-space: nowrap; }
tr:last-child td { border-bottom: none; }
tr:hover td { background: rgba(255,255,255,.02); }
.mono { font-family: 'Consolas', monospace; font-size: 11px; }
.bw { background: var(--wn2); color: var(--wn); padding: 2px 8px; border-radius: 20px; font-size: 10px; font-weight: 600; }
.bl2 { background: var(--ls2); color: var(--ls); padding: 2px 8px; border-radius: 20px; font-size: 10px; font-weight: 600; }
.pb-wrap { background: rgba(255,255,255,.05); border-radius: 3px; height: 5px; width: 70px; display: inline-block; vertical-align: middle; overflow: hidden; }
.pb { height: 5px; border-radius: 3px; }
footer { text-align: center; padding: 32px; color: var(--mu2); font-size: 11px; border-top: 1px solid var(--bd); margin-top: 16px; letter-spacing: .3px; }
@media (max-width: 900px) { .g2,.g3,.g8 { grid-template-columns: 1fr 1fr; } .pg { padding: 16px; } }
</style>
</head>
<body>

<nav>
  <div class="logo">GC <span>Analytics</span><sub>Ciência de Dados</sub></div>
  <button class="tab on" onclick="show('ov',this)">Visão Geral</button>
  <button class="tab"    onclick="show('mp',this)">Análise de Mapas</button>
  <button class="tab"    onclick="show('st',this)">Estatísticas</button>
  <button class="tab"    onclick="show('hi',this)">Histórico</button>
  <div class="nav-tag">n=""" + str(D.get("total", 0)) + """ partidas</div>
</nav>

<div class="pg on" id="p-ov">
  <div class="g g8" style="margin-bottom:16px" id="scards"></div>
  <div class="g g3" style="margin-bottom:16px">
    <div class="hi-card">
      <div class="hi-label">🏆 Melhor Mapa</div>
      <div class="hi-val ac" id="ov-melhor"></div>
      <div class="hi-desc" id="ov-melhor-desc"></div>
    </div>
    <div class="hi-card">
      <div class="hi-label">📈 Tendência de Rating</div>
      <div class="hi-val" id="ov-tend"></div>
      <div class="hi-desc" id="ov-tend-desc"></div>
    </div>
    <div class="hi-card">
      <div class="hi-label">⚠️ Mapa a Melhorar</div>
      <div class="hi-val ls" id="ov-pior"></div>
      <div class="hi-desc" id="ov-pior-desc"></div>
    </div>
  </div>
  <div class="g g2" style="margin-bottom:16px">
    <div class="c"><div class="ct"><span class="ct-dot"></span>Evolução de RP acumulado</div><div style="height:140px"><canvas id="c-rp"></canvas></div></div>
    <div class="c"><div class="ct"><span class="ct-dot"></span>Win Rate móvel (janela de 10 partidas)</div><div style="height:140px"><canvas id="c-wrmov"></canvas></div></div>
  </div>
  <div class="g g2">
    <div class="c"><div class="ct"><span class="ct-dot"></span>Últimas 40 partidas</div><div style="height:80px"><canvas id="c-streak"></canvas></div></div>
    <div class="c"><div class="ct"><span class="ct-dot"></span>Rating + K/D Média Móvel (10 partidas)</div><div style="height:80px"><canvas id="c-rt"></canvas></div></div>
  </div>
</div>

<div class="pg" id="p-mp">
  <div class="g g3" style="margin-bottom:16px" id="map-highlights"></div>
  <div class="sec">
    <div class="sec-hdr">
      <span class="sec-title">Win Rate por Mapa</span>
      <span class="sec-sub">Proporção de vitórias e derrotas em cada mapa jogado</span>
    </div>
    <div class="g g-auto" id="donuts-grid"></div>
  </div>
  <div class="g g2" style="margin-bottom:16px">
    <div class="c"><div class="ct"><span class="ct-dot"></span>Radar — K/D · Win Rate · Kills</div><div style="height:300px"><canvas id="c-radar"></canvas></div></div>
    <div class="c"><div class="ct"><span class="ct-dot"></span>K/D médio por mapa</div><div style="height:300px"><canvas id="c-kdm"></canvas></div></div>
  </div>
  <div class="g g2" style="margin-bottom:16px">
    <div class="c"><div class="ct"><span class="ct-dot"></span>Distribuição K/D por mapa (média ± desvio padrão)</div><div style="height:260px"><canvas id="c-box"></canvas></div></div>
    <div class="c"><div class="ct"><span class="ct-dot"></span>Kills médias por mapa</div><div style="height:260px"><canvas id="c-km"></canvas></div></div>
  </div>
  <div class="sec">
    <div class="sec-hdr">
      <span class="sec-title">Tabela completa por mapa</span>
      <span class="sec-sub">Todos os mapas com pelo menos 3 partidas</span>
      <span class="sec-badge">Mann-Whitney U</span>
    </div>
    <div class="c tw"><table id="t-map"><thead></thead><tbody></tbody></table></div>
  </div>
</div>

<div class="pg" id="p-st">
  <div class="sec">
    <div class="sec-hdr">
      <span class="sec-title">Estatística Descritiva</span>
      <span class="sec-sub">Média, desvio padrão, quartis, assimetria e curtose</span>
    </div>
    <div class="c tw"><table id="t-desc"><thead></thead><tbody></tbody></table></div>
  </div>
  <div class="sec">
    <div class="sec-hdr">
      <span class="sec-title">Distribuições</span>
      <span class="sec-sub">Histograma + KDE · linha amarela = média · linha cinza = mediana</span>
    </div>
    <div class="g g2">
      <div class="c"><div class="ct"><span class="ct-dot"></span>Kills por partida</div><div style="height:190px"><canvas id="c-dk"></canvas></div></div>
      <div class="c"><div class="ct"><span class="ct-dot"></span>Deaths por partida</div><div style="height:190px"><canvas id="c-dd"></canvas></div></div>
      <div class="c"><div class="ct"><span class="ct-dot"></span>K/D Ratio</div><div style="height:190px"><canvas id="c-dkdr"></canvas></div></div>
      <div class="c"><div class="ct"><span class="ct-dot"></span>RP por partida</div><div style="height:190px"><canvas id="c-drp"></canvas></div></div>
    </div>
  </div>
  <div class="sec">
    <div class="sec-hdr">
      <span class="sec-title">Matriz de Correlação</span>
      <span class="sec-sub">Pearson · Verde = positiva · Vermelho = negativa</span>
      <span class="sec-badge">[-1, 1]</span>
    </div>
    <div class="c"><div id="corr"></div></div>
  </div>
</div>

<div class="pg" id="p-hi">
  <div class="sec">
    <div class="sec-hdr"><span class="sec-title" id="hi-hdr">Histórico</span></div>
    <div class="c tw">
      <table>
        <thead><tr><th>#</th><th>Data</th><th>Mapa</th><th>Resultado</th><th>Placar</th><th>K / A / D</th><th>K/D</th><th>RP</th><th>Rating</th></tr></thead>
        <tbody id="t-hi"></tbody>
      </table>
    </div>
  </div>
</div>

<footer>
  GC Analytics · Projeto Acadêmico — Análise e Visualização de Dados<br>
  Made by Guilherme Alcantara, 2026
</footer>

<script>
const D = """ + data_js + """;
const MC = ['#f04a24','#3b82f6','#10b981','#f59e0b','#8b5cf6','#ec4899','#06b6d4','#84cc16','#f97316','#ff6b47'];
const CH = {};  
const go = () => ({ color: 'rgba(255,255,255,.04)' });
const tk = (s = 10) => ({ color: '#7a85a3', font: { size: s } });

function show(id, btn) {
  document.querySelectorAll('.pg').forEach(p => p.classList.remove('on'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('on'));
  document.getElementById('p-' + id).classList.add('on');
  btn.classList.add('on');
}

function mk(id, cfg) {
  if (CH[id]) CH[id].destroy();
  CH[id] = new Chart(document.getElementById(id), cfg);
}

function histogram(data, bins = 22) {
  const mn = Math.min(...data), mx = Math.max(...data), w = (mx - mn) / bins || 1;
  const edges = Array.from({ length: bins }, (_, i) => +(mn + i * w).toFixed(2));
  const counts = new Array(bins).fill(0);
  data.forEach(v => { let b = Math.floor((v - mn) / w); if (b >= bins) b = bins - 1; counts[b]++; });
  return { edges, counts };
}

function kde(data, pts = 60) {
  const mn = Math.min(...data), mx = Math.max(...data);
  const m = data.reduce((s, v) => s + v, 0) / data.length;
  const sd = Math.sqrt(data.reduce((s, v) => s + (v - m) ** 2, 0) / data.length) || 1;
  const bw = 1.06 * sd * Math.pow(data.length, -0.2);
  const xs = Array.from({ length: pts }, (_, i) => mn + (mx - mn) * i / (pts - 1));
  const ys = xs.map(x => data.reduce((s, d) => s + Math.exp(-0.5 * ((x - d) / bw) ** 2) / (bw * Math.sqrt(2 * Math.PI)), 0) / data.length);
  return { xs, ys };
}

function distChart(id, data, color) {
  const { edges, counts } = histogram(data);
  const { xs, ys } = kde(data);
  const mxC = Math.max(...counts), sc = mxC / Math.max(...ys);
  const mean = data.reduce((s, v) => s + v, 0) / data.length;
  const sorted = [...data].sort((a, b) => a - b);
  const med = sorted.length % 2 ? sorted[Math.floor(sorted.length / 2)] : (sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2;
  mk(id, {
    data: { datasets: [
      { type: 'bar', data: edges.map((v, i) => ({ x: v, y: counts[i] })), backgroundColor: color + '25', borderColor: color + '55', borderWidth: 1, barPercentage: 1, categoryPercentage: 1 },
      { type: 'line', data: xs.map((x, i) => ({ x, y: ys[i] * sc })), borderColor: color, borderWidth: 2, pointRadius: 0, tension: .4, fill: false },
      { type: 'line', data: [{ x: mean, y: 0 }, { x: mean, y: mxC * .9 }], borderColor: '#f59e0b', borderWidth: 1.5, borderDash: [5, 3], pointRadius: 0 },
      { type: 'line', data: [{ x: med,  y: 0 }, { x: med,  y: mxC * .7 }], borderColor: '#7a85a3', borderWidth: 1.5, borderDash: [3, 4], pointRadius: 0 },
    ]},
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { x: { type: 'linear', grid: go(), ticks: tk(9) }, y: { grid: go(), ticks: tk() } } }
  });
}

// Visão Geral
(function() {
  const M = D.matches, S = D.serie, T = D.tendencia;
  let sc = 0, st = '';
  for (const m of M) { if (!sc) { st = m.vitoria ? 'V' : 'D'; sc = 1; } else if ((m.vitoria && st==='V') || (!m.vitoria && st==='D')) sc++; else break; }

  document.getElementById('scards').innerHTML = [
    ['Partidas',      D.total,                                          '',                        ''],
    ['Win Rate',      D.wr + '%',                                       D.wr>=50?'wn':'ls',        D.wins+'V  '+D.losses+'D'],
    ['K/D Médio',     D.avg_kdr,                                        D.avg_kdr>=1?'wn':'ls',    ''],
    ['Kills/jogo',    D.avg_kills,                                      'ac',                      ''],
    ['Assists/jogo',  D.avg_assists,                                    'bl',                      ''],
    ['RP no Período', (D.rp_total>=0?'+':'') + D.rp_total,             D.rp_total>=0?'wn':'ls',   ''],
    ['Rating atual',  D.rating,                                         'gd',                      ''],
  ].map(([l,v,c,s]) => `<div class="c"><div class="sl">${l}</div><div class="sv ${c}">${v}</div>${s?`<div class="ss">${s}</div>`:''}</div>`).join('');

  const mP = D.por_mapa[D.melhor_mapa] || {}, pP = D.por_mapa[D.pior_mapa] || {};
  document.getElementById('ov-melhor').textContent      = D.melhor_mapa.toUpperCase();
  document.getElementById('ov-melhor-desc').textContent = mP.n ? `K/D: ${mP.kdr} · WR: ${mP.wr}% · ${mP.n} partidas` : '';
  document.getElementById('ov-tend').textContent        = T.label.split(' ').slice(0,2).join(' ');
  document.getElementById('ov-tend').className          = 'hi-val ' + (T.crescendo ? 'wn' : 'ls');
  document.getElementById('ov-tend-desc').textContent   = T.label;
  document.getElementById('ov-pior').textContent        = D.pior_mapa.toUpperCase();
  document.getElementById('ov-pior-desc').textContent   = pP.n ? `K/D: ${pP.kdr} · WR: ${pP.wr}% · ${pP.n} partidas` : '';

  mk('c-rp', { type:'line', data:{ labels:S.map((_,i)=>i+1), datasets:[{ data:S.map(s=>s.rp_acum), borderColor:'#f04a24', backgroundColor:'rgba(240,74,36,.07)', fill:true, tension:.4, pointRadius:0, borderWidth:2 }]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{display:false}, y:{grid:go(),ticks:tk()} }}});
  mk('c-wrmov', { type:'line', data:{ labels:S.map((_,i)=>i+1), datasets:[ { data:S.map(s=>+(s.wr_mm10*100).toFixed(1)), borderColor:'#10b981', backgroundColor:'rgba(16,185,129,.07)', fill:true, tension:.4, pointRadius:0, borderWidth:2 }, { data:S.map(()=>50), borderColor:'rgba(255,255,255,.1)', borderWidth:1, borderDash:[4,3], pointRadius:0 } ]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{display:false}, y:{ min:0, max:100, grid:go(), ticks:{...tk(), callback:v=>v+'%'} }}}});
  const l40 = [...M].slice(0,40).reverse();
  mk('c-streak', { type:'bar', data:{ labels:l40.map((_,i)=>i+1), datasets:[{ data:l40.map(()=>1), backgroundColor:l40.map(m=>m.vitoria?'rgba(16,185,129,.7)':'rgba(244,63,94,.6)'), borderWidth:0, barPercentage:.9 }]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{x:{display:false},y:{display:false}}}});
  mk('c-rt', { data:{ labels:S.map((_,i)=>i+1), datasets:[ { type:'line', label:'Rating', data:S.map(s=>s.rating), borderColor:'#f59e0b', borderWidth:2, pointRadius:0, tension:.4, yAxisID:'y' }, { type:'line', label:'K/D MM(10)', data:S.map(s=>s.kdr_mm10), borderColor:'#3b82f6', borderWidth:1.5, pointRadius:0, tension:.4, borderDash:[4,3], yAxisID:'y2' } ]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:true,position:'top',labels:{color:'#7a85a3',font:{size:9},boxWidth:8}}}, scales:{ x:{display:false}, y:{position:'left',ticks:{color:'#f59e0b',font:{size:9}},grid:go()}, y2:{position:'right',ticks:{color:'#3b82f6',font:{size:9}},grid:{display:false}} }}});
})();

// Análise de Mapas
(function() {
  const P = D.por_mapa, ents = Object.entries(P);
  if (!ents.length) return;

  const porKdr = [...ents].sort((a,b) => b[1].kdr-a[1].kdr);
  const porWr  = [...ents].sort((a,b) => b[1].wr-a[1].wr);
  const best = porKdr[0], worst = porKdr[porKdr.length-1], bestWr = porWr[0];

  document.getElementById('map-highlights').innerHTML = `
    <div class="hi-card"><div class="hi-label">🥇 Melhor K/D</div><div class="hi-val wn" style="text-transform:capitalize">${best[0]}</div><div class="hi-desc">K/D: ${best[1].kdr} ± ${best[1].kdr_std}<br>WR: ${best[1].wr}% em ${best[1].n} partidas${best[1].destaque?'<br>✅ Estatisticamente superior':''}</div></div>
    <div class="hi-card"><div class="hi-label">🎯 Maior Win Rate</div><div class="hi-val ac" style="text-transform:capitalize">${bestWr[0]}</div><div class="hi-desc">Win Rate: ${bestWr[1].wr}% (${bestWr[1].wins}/${bestWr[1].n})<br>K/D: ${bestWr[1].kdr}</div></div>
    <div class="hi-card"><div class="hi-label">⚠️ Pior K/D</div><div class="hi-val ls" style="text-transform:capitalize">${worst[0]}</div><div class="hi-desc">K/D: ${worst[1].kdr} ± ${worst[1].kdr_std}<br>WR: ${worst[1].wr}% em ${worst[1].n} partidas</div></div>`;

  const grid = document.getElementById('donuts-grid');
  grid.innerHTML = '';
  ents.forEach(([mapa, s], i) => {
    const wrap = document.createElement('div');
    wrap.className = 'c';
    wrap.style.cssText = 'padding:16px;display:flex;flex-direction:column;align-items:center;gap:8px';
    wrap.innerHTML = `
      <div style="font-size:10px;font-weight:600;color:var(--mu);text-transform:uppercase;letter-spacing:.6px">${mapa}</div>
      <div style="position:relative;width:130px;height:130px">
        <canvas id="donut-${i}"></canvas>
        <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center">
          <span style="font-size:22px;font-weight:700;color:${s.wr>=50?'#10b981':'#f43f5e'}">${s.wr}%</span>
          <span style="font-size:10px;color:var(--mu)">${s.wins}V ${s.n-s.wins}D</span>
        </div>
      </div>
      <div style="font-size:11px;color:var(--mu)">${s.n} partidas</div>`;
    grid.appendChild(wrap);
    mk(`donut-${i}`, { type:'doughnut', data:{ datasets:[{ data:[s.wins,s.n-s.wins], backgroundColor:[s.wr>=50?'rgba(16,185,129,.85)':'rgba(244,63,94,.85)','rgba(255,255,255,.06)'], borderWidth:0, hoverOffset:4 }]}, options:{ responsive:true, maintainAspectRatio:false, cutout:'72%', plugins:{ legend:{display:false}, tooltip:{callbacks:{label:ctx=>ctx.dataIndex===0?`Vitórias: ${s.wins}`:`Derrotas: ${s.n-s.wins}`}} }}});
  });

  const mapNames = ents.map(([k]) => k);
  const top6 = ents.slice(0, 6);
  const norm = (val, mn, mx) => mx===mn ? 50 : Math.round((val-mn)/(mx-mn)*100);
  const vals = key => ents.map(([,v]) => v[key]);
  const [minK,maxK] = [Math.min(...vals('kdr')),   Math.max(...vals('kdr'))];
  const [minW,maxW] = [Math.min(...vals('wr')),    Math.max(...vals('wr'))];
  const [minKl,maxKl]=[Math.min(...vals('kills_med')),Math.max(...vals('kills_med'))];

  mk('c-radar', { type:'radar', data:{ labels:['K/D','Win Rate','Kills'], datasets:top6.map(([mp,s],i)=>({ label:mp, data:[norm(s.kdr,minK,maxK),norm(s.wr,minW,maxW),norm(s.kills_med,minKl,maxKl)], borderColor:MC[i%10], backgroundColor:MC[i%10]+'22', borderWidth:2, pointRadius:3, pointBackgroundColor:MC[i%10] })) }, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:true,position:'right',labels:{color:'#e2e8f5',font:{size:10},boxWidth:10,padding:8}}}, scales:{r:{ backgroundColor:'rgba(255,255,255,.02)', grid:{color:'rgba(255,255,255,.08)'}, angleLines:{color:'rgba(255,255,255,.08)'}, pointLabels:{color:'#7a85a3',font:{size:11}}, ticks:{display:false}, min:0, max:100 }}}});
  mk('c-kdm', { type:'bar', indexAxis:'y', data:{ labels:mapNames, datasets:[{ data:ents.map(([,v])=>v.kdr), backgroundColor:MC, borderWidth:0, borderRadius:4 }]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{min:0,grid:go(),ticks:tk()}, y:{grid:{display:false},ticks:{color:'#e2e8f5',font:{size:11,weight:'500'}}} }}});
  mk('c-box', { type:'bar', data:{ labels:top6.map(([k])=>k), datasets:[ { label:'Intervalo (±DP)', data:top6.map(([,v])=>[+(v.kdr-v.kdr_std).toFixed(3),+(v.kdr+v.kdr_std).toFixed(3)]), backgroundColor:MC.map(c=>c+'44'), borderColor:MC, borderWidth:2, borderRadius:4 }, { type:'scatter', label:'Média', data:top6.map(([,v],i)=>({x:i,y:v.kdr})), backgroundColor:MC, pointRadius:7 } ]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:true,position:'top',labels:{color:'#7a85a3',font:{size:10},boxWidth:10}}}, scales:{ x:{ticks:{color:'#e2e8f5',font:{size:10}}}, y:{grid:go(),ticks:tk()} }}});
  mk('c-km', { type:'bar', indexAxis:'y', data:{ labels:mapNames, datasets:[{ data:ents.map(([,v])=>v.kills_med), backgroundColor:MC.map(c=>c+'99'), borderWidth:0, borderRadius:4 }]}, options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{grid:go(),ticks:tk()}, y:{grid:{display:false},ticks:{color:'#e2e8f5',font:{size:11}}} }}});

  document.querySelector('#t-map thead').innerHTML = '<tr><th>Mapa</th><th>Partidas</th><th>Vitórias</th><th>Win Rate</th><th>K/D Médio</th><th>±DP</th><th>Mediana K/D</th><th>Kills/jogo</th><th>RP Total</th><th>p-valor</th></tr>';
  document.querySelector('#t-map tbody').innerHTML = ents.map(([mapa,s],i) => `<tr>
    <td style="font-weight:600;color:${MC[i%10]};text-transform:capitalize">${mapa}${s.destaque?' ⭐':''}</td>
    <td class="mu">${s.n}</td><td>${s.wins}</td>
    <td><span class="${s.wr>=50?'bw':'bl2'}">${s.wr}%</span> <span class="pb-wrap"><span class="pb" style="width:${s.wr}%;background:${s.wr>=50?'#10b981':'#f43f5e'}"></span></span></td>
    <td class="${s.kdr>=1?'wn':'ls'} mono">${s.kdr}</td>
    <td class="mu mono">${s.kdr_std}</td><td class="mono">${s.kdr_med}</td>
    <td class="mono">${s.kills_med}</td>
    <td class="${s.rp>=0?'wn':'ls'}">${s.rp>=0?'+':''}${s.rp}</td>
    <td class="${s.p_val<0.05?'wn':'mu'} mono">${s.p_val<0.001?'<.001':s.p_val.toFixed(3)}</td>
  </tr>`).join('');
})();

// Estatísticas
(function() {
  const desc = D.desc, cols = Object.keys(desc), mets = Object.keys(desc[cols[0]]);
  const labels = { mean:'Média (μ)', std:'Desvio Padrão (σ)', min:'Mínimo', max:'Máximo', Q1:'Q1 (25%)', med:'Mediana', Q3:'Q3 (75%)', IQR:'IQR', skew:'Assimetria', kurt:'Curtose' };
  document.querySelector('#t-desc thead').innerHTML = '<tr><th>Métrica</th>' + cols.map(c=>`<th>${c}</th>`).join('') + '</tr>';
  document.querySelector('#t-desc tbody').innerHTML = mets.map(m => '<tr><td style="color:var(--mu);font-weight:500">' + (labels[m]||m) + '</td>' + cols.map(c=>`<td class="mono">${desc[c][m]??'—'}</td>`).join('') + '</tr>').join('');

  const M = D.matches;
  distChart('c-dk',   M.map(m=>m.kills),  '#f04a24');
  distChart('c-dd',   M.map(m=>m.deaths), '#f43f5e');
  distChart('c-dkdr', M.map(m=>m.kdr),    '#10b981');
  distChart('c-drp',  M.map(m=>m.rp),     '#3b82f6');

  const corr = D.corr, keys = Object.keys(corr);
  let html = '<table style="border-collapse:separate;border-spacing:4px"><tr><td></td>' + keys.map(k=>`<td style="text-align:center;font-size:10px;color:var(--mu);padding-bottom:6px;font-weight:500">${k}</td>`).join('') + '</tr>';
  keys.forEach(row => {
    html += `<tr><td style="font-size:10px;color:var(--mu);padding-right:8px;font-weight:500;white-space:nowrap">${row}</td>`;
    keys.forEach(col => {
      const v = corr[row][col], abs = Math.abs(v);
      const bg = row===col ? 'rgba(255,255,255,.06)' : v>0 ? `rgba(16,185,129,${(abs*.8+.05).toFixed(2)})` : `rgba(244,63,94,${(abs*.8+.05).toFixed(2)})`;
      html += `<td style="background:${bg};width:68px;height:68px;text-align:center;border-radius:7px;vertical-align:middle"><span class="mono" style="font-size:11px;font-weight:600;color:${abs>0.4&&row!==col?'#fff':'var(--mu)'}">${v.toFixed(2)}</span></td>`;
    });
    html += '</tr>';
  });
  document.getElementById('corr').innerHTML = html + '</table>';
})();

// Histórico
(function() {
  document.getElementById('hi-hdr').textContent = `Histórico — ${D.total} partidas`;
  document.getElementById('t-hi').innerHTML = D.matches.map((m, i) => `<tr>
    <td class="mu">${D.total-i}</td>
    <td class="mu" style="font-size:11px">${m.data}</td>
    <td style="text-transform:capitalize;font-weight:600">${m.mapa||'—'}</td>
    <td class="${m.vitoria?'wn':'ls'}" style="font-weight:700">${m.vitoria?'V':'D'}</td>
    <td style="font-weight:600">${m.sA}—${m.sB}</td>
    <td>${m.kills}/${m.assists}/${m.deaths}</td>
    <td class="${m.kdr>=1?'wn':m.kdr>=.8?'gd':'ls'} mono">${(+m.kdr).toFixed(2)}</td>
    <td class="${m.rp>=0?'wn':'ls'}">${m.rp>=0?'+':''}${m.rp}</td>
    <td class="mu">${m.rating}</td>
  </tr>`).join('');
})();
</script>
</body>
</html>"""


if __name__ == "__main__":
    print("\n  🎮  GC Analytics")
    print("  ──────────────────────────────────")
    print("  http://localhost:5001")
    print("  Clique em Analisar na extensão\n")
    app.run(host="localhost", port=5001, debug=False)
