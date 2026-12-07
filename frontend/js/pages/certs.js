/* 皮革鞣制台 · 出厂鞣制签 */
(function () {
  const api = "/api/certs";
  const title = "出厂鞣制签";
  async function refresh() {
    const rows = await LT.get(api);
    LT.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "status", "note"]);
    const sum = await LT.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  async function loadIssue() {
    const pol = await LT.get(api + "/policy/verification");
    const pb = document.getElementById("policy-box");
    if (pb) pb.textContent = JSON.stringify(pol, null, 2);
    const items = await LT.get(api + "/issue-list");
    LT.renderTable(document.getElementById("issue-list"), items.items || [], ["id", "cert_no", "drum_no", "status"]);
  }
  // 裁边核查附页 + 签章徽：缺一格即红，绝不随 status 皮肤变绿。
  async function showBadge(certId) {
    const [badge, appendix, cross] = await Promise.all([
      LT.get(api + "/" + certId + "/badge"),
      LT.get(api + "/" + certId + "/appendix"),
      LT.get(api + "/" + certId + "/cross"),
    ]);
    const box = document.getElementById("badge-box");
    if (!box) return;
    const chip = badge.issued ? "ok" : "warn";
    box.innerHTML = `<div class="chip ${chip}">${badge.issued ? "已签发" : "未齐套/草稿"}</div> ` +
      `<span class="muted">缺: ${(badge.missing || []).join("、") || "无"} · 外发徽=${badge.outbound_badge} ` +
      `· 物流=${badge.logistics} · 核验号=${badge.verify_no ?? "无"}</span><br/>` +
      `<span class="muted">核对账实: ` +
      ["chrome_slot", "pickle_slot", "dry_slot"].map(k => `${k}=${cross[k].source_match}`).join(" ") + `</span>`;
  }
  function bind() {
    LT.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => LT.flash(e, true));
    const issueBtn = document.getElementById("btn-issue");
    if (issueBtn) issueBtn.onclick = () => loadIssue().catch((e) => LT.flash(e, true));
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
    const badgeBtn = document.getElementById("btn-badge");
    if (badgeBtn) badgeBtn.onclick = async () => {
      try {
        const id = document.getElementById("badge-id").value.trim();
        await showBadge(id);
      } catch (ex) { LT.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await LT.boot(title); await refresh(); await loadIssue(); }
      catch (e) { LT.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
