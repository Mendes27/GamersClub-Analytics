// popup_amigos.js — versão com coleta de amigos
// Para usar: renomeie este arquivo para popup.js (e salve o original como popup_backup.js)

const sleep  = ms => new Promise(r => setTimeout(r, ms));
const SERVER = "http://localhost:5001";

// ══════════════════════════════════════════════════
// EDITE AQUI — IDs dos seus amigos no GC
// ID aparece na URL: gamersclub.com.br/jogador/12345
// ══════════════════════════════════════════════════
const AMIGOS = {
  "Luan": "2422839",
  "MXZ":  "727411",
};

function setStatus(msg, type="") {
  const el = document.getElementById("status");
  el.textContent = msg;
  el.className   = type;
}
function setProgress(pct) {
  document.getElementById("progress").classList.add("show");
  document.getElementById("pbar").style.width = pct + "%";
}

document.getElementById("btnRun").addEventListener("click", async () => {
  const btn      = document.getElementById("btnRun");
  const months   = +document.getElementById("monthCount").value;
  const playerId = document.getElementById("playerId").value.trim();
  btn.disabled   = true;
  setProgress(5);
  setStatus("Verificando servidor...", "load");

  try {
    await fetch(`${SERVER}/ping`, { signal: AbortSignal.timeout(2000) });
  } catch {
    setStatus("❌ Rode: python server_amigos.py", "err");
    btn.disabled = false;
    return;
  }

  // Monta lista de meses
  const monthList = [];
  const now = new Date();
  for (let i = 0; i < months; i++) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    monthList.push(`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}`);
  }

  // Garante aba do GC aberta
  let [tab] = await chrome.tabs.query({ url: "https://gamersclub.com.br/*" });
  if (!tab) {
    tab = await chrome.tabs.create({ url: "https://gamersclub.com.br/my-matches" });
    await sleep(3000);
  }

  try {
    // ── 1. Suas partidas ───────────────────────────────────────
    const myMatches = [];
    for (let i = 0; i < monthList.length; i++) {
      setStatus(`Coletando suas partidas — ${monthList[i]}...`, "load");
      setProgress(5 + (i / monthList.length) * 35);
      const r = await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        func:   coletarMes,
        args:   [monthList[i], playerId],
      });
      myMatches.push(...(r[0]?.result || []));
      if (i < monthList.length - 1) await sleep(2300);
    }

    if (!myMatches.length) {
      setStatus("❌ Nenhuma partida encontrada. Está logado no GC?", "err");
      btn.disabled = false;
      return;
    }

    // ── 2. Partidas dos amigos ─────────────────────────────────
    const playersData = {};
    const entries = Object.entries(AMIGOS);

    for (let i = 0; i < entries.length; i++) {
      const [nome, id] = entries[i];
      setStatus(`Coletando ${nome} (${i+1}/${entries.length})...`, "load");
      setProgress(40 + (i / entries.length) * 40);

      const partidas = [];
      for (let j = 0; j < monthList.length; j++) {
        const r = await chrome.scripting.executeScript({
          target: { tabId: tab.id },
          func:   coletarMes,
          args:   [monthList[j], id],
        });
        const resultado = r[0]?.result || [];
        partidas.push(...resultado);
        console.log(`[${nome}] ${monthList[j]}: ${resultado.length} partidas`);
        await sleep(2300);
      }

      console.log(`[${nome}] TOTAL: ${partidas.length} partidas`);
      playersData[nome] = partidas;
    }

    // ── 3. Envia pro servidor ──────────────────────────────────
    setStatus("Calculando análise...", "load");
    setProgress(85);

    const res = await fetch(`${SERVER}/analyze`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ matches: myMatches, players: playersData }),
    });

    if (!res.ok) throw new Error(`Servidor retornou ${res.status}`);
    const { url, total } = await res.json();

    setProgress(100);
    setStatus(`✅ ${total} partidas analisadas!`, "ok");
    await sleep(400);
    chrome.tabs.create({ url });

  } catch(e) {
    setStatus("❌ " + e.message, "err");
    console.error(e);
  }

  btn.disabled = false;
});

// ── Roda dentro do contexto do gamersclub.com.br ──────────────
async function coletarMes(mes, playerId) {
  const all = []; let page = 1, total = 1;
  while (page <= total) {
    const qs = playerId ? `?playerId=${playerId}` : "";
    try {
      const r = await fetch(
        `/players/get_playerLobbyResults/${mes}/${page}${qs}`,
        { credentials: "include", headers: { "X-Requested-With": "XMLHttpRequest" } }
      );
      const d = await r.json();
      if (!d.success) break;
      total = parseInt(d.pagination?.pages_total || 1);
      all.push(...(d.lista || []));
      page++;
      if (page <= total) await new Promise(r => setTimeout(r, 2200));
    } catch { break; }
  }
  return all;
}
