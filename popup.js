// popup.js — versão simples (só seus dados)
// Para usar comparação de amigos: veja popup_amigos.js

const sleep  = ms => new Promise(r => setTimeout(r, ms));
const SERVER = "http://localhost:5001";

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
    setStatus("❌ Rode: python server.py", "err");
    btn.disabled = false;
    return;
  }

  const monthList = [];
  const now = new Date();
  for (let i = 0; i < months; i++) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    monthList.push(`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}`);
  }

  let [tab] = await chrome.tabs.query({ url: "https://gamersclub.com.br/*" });
  if (!tab) {
    tab = await chrome.tabs.create({ url: "https://gamersclub.com.br/my-matches" });
    await sleep(3000);
  }

  try {
    const myMatches = [];
    for (let i = 0; i < monthList.length; i++) {
      setStatus(`Coletando ${monthList[i]}... (${i+1}/${monthList.length})`, "load");
      setProgress(10 + (i / monthList.length) * 75);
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

    setStatus("Calculando análise...", "load");
    setProgress(90);

    const res = await fetch(`${SERVER}/analyze`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ matches: myMatches, players: {} }),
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
