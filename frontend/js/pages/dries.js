/* 皮革鞣制台 · 干燥定型 */
(function () {
  const api = "/api/dries";
  const title = "干燥定型";
  async function refresh() {
    const rows = await LT.get(api);
    LT.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await LT.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  async function loadTruckDock() {
    const box = document.getElementById("truckdock-box");
    if (!box) return;
    const board = await LT.get("/api/dries/truckdock");
    box.innerHTML = (board.rows || []).map(r =>
      `<div><span class="chip ${r.green ? "ok" : "warn"}">${r.green ? "可装车" : "禁装"}</span> ` +
      `<span class="muted">${r.cert_no} · ${r.drum_no} · ${r.status} · ${r.reason || ""}</span></div>`
    ).join("") || '<p class="muted">暂无证</p>';
  }
  function bind() {
    LT.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => LT.flash(e, true));
    const td = document.getElementById("btn-truckdock");
    if (td) td.onclick = () => loadTruckDock().catch((e) => LT.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await LT.post(api, body);
        LT.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { LT.flash(ex, true); }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await LT.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        LT.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { LT.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await LT.boot(title); await refresh(); await loadTruckDock(); }
      catch (e) { LT.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
