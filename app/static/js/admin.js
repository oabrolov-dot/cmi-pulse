/* Admin CMS Dashboard Logic */
(function () {
  const loginCard = document.getElementById("loginCard");
  const dash = document.getElementById("adminDash");

  async function loadOverview() {
    const res = await fetch("/api/admin/overview");
    if (res.status === 401) {
      loginCard.style.display = "block";
      dash.style.display = "none";
      return;
    }
    const data = await res.json();
    loginCard.style.display = "none";
    dash.style.display = "block";

    // Pending validations
    const pBox = document.getElementById("pendingBox");
    if (!data.pending_validations.length) {
      pBox.innerHTML = `<div style="color:var(--text-muted);">Нет ожидающих подтверждения скачков.</div>`;
    } else {
      pBox.innerHTML = `<table class="data-table"><thead><tr><th>Mineral</th><th>Country</th><th>Stage</th><th>Year</th><th>YoY %</th><th>Action</th></tr></thead><tbody>` +
        data.pending_validations.map((v) => `
          <tr>
            <td>${v.mineral_id}</td><td>${v.country_iso3}</td><td>${v.stage}</td><td>${v.year}</td>
            <td class="mono">${v.yoy_pct}%</td>
            <td>
              <button class="btn" onclick="resolveVal(${v.id}, 'approved')">Approve</button>
              <button class="btn" onclick="resolveVal(${v.id}, 'rejected')">Reject</button>
            </td>
          </tr>
        `).join("") + `</tbody></table>`;
    }

    // Factors
    document.getElementById("factorsBox").innerHTML = `<table class="data-table"><thead><tr><th>From</th><th>To</th><th>Factor</th></tr></thead><tbody>` +
      data.conversion_factors.map((f) => `<tr><td>${f.from_unit}</td><td>${f.to_unit}</td><td class="mono">${f.factor}</td></tr>`).join("") + `</tbody></table>`;

    // HS
    document.getElementById("hsBox").innerHTML = `<table class="data-table"><thead><tr><th>Mineral</th><th>HS</th><th>Form</th></tr></thead><tbody>` +
      data.hs_mapping.map((h) => `<tr><td>${h.mineral_id}</td><td class="mono">${h.hs_code}</td><td>${h.stage_form}</td></tr>`).join("") + `</tbody></table>`;

    // ETL runs
    document.getElementById("etlRunsBox").innerHTML = `<table class="data-table"><thead><tr><th>Connector</th><th>Status</th><th>Rows</th><th>Time</th></tr></thead><tbody>` +
      data.etl_runs.map((r) => `<tr><td>${r.connector}</td><td>${r.status}</td><td class="mono">${r.records_processed}</td><td style="font-size:11px;">${r.finished_at.slice(0,19)}</td></tr>`).join("") + `</tbody></table>`;

    // Search misses
    document.getElementById("missesBox").innerHTML = `<table class="data-table"><thead><tr><th>Query</th><th>Lang</th><th>Count</th></tr></thead><tbody>` +
      data.search_misses.map((m) => `<tr><td>${m.query}</td><td>${m.lang}</td><td class="mono">${m.cnt}</td></tr>`).join("") + `</tbody></table>`;

    // Audit
    document.getElementById("auditBox").innerHTML = `<table class="data-table"><thead><tr><th>Actor</th><th>Action</th><th>Entity</th><th>ID</th><th>Time</th></tr></thead><tbody>` +
      data.audit_log.map((a) => `<tr><td>${a.actor}</td><td>${a.action}</td><td>${a.entity}</td><td class="mono">${a.entity_id}</td><td style="font-size:11px;">${a.created_at}</td></tr>`).join("") + `</tbody></table>`;
  }

  window.runETL = async function (connector) {
    const url = connector ? `/api/admin/etl/run?connector=${connector}` : "/api/admin/etl/run";
    const res = await fetch(url, { method: "POST" });
    if (res.ok) {
      window.showToast("ETL finished");
      loadOverview();
    }
  };

  window.resolveVal = async function (id, decision) {
    const res = await fetch(`/api/admin/validations/${id}/${decision}`, { method: "POST" });
    if (res.ok) {
      window.showToast(`Validation ${decision}`);
      loadOverview();
    }
  };

  document.getElementById("adminLoginForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: document.getElementById("admUser").value,
        password: document.getElementById("admPass").value,
        totp: document.getElementById("admTotp").value,
      }),
    });
    if (res.ok) loadOverview();
    else window.showToast("Invalid credentials or 2FA");
  });

  document.getElementById("admLogoutBtn")?.addEventListener("click", async () => {
    await fetch("/api/admin/logout", { method: "POST" });
    loadOverview();
  });

  document.getElementById("factorForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/admin/factors", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        from_unit: document.getElementById("fFrom").value,
        to_unit: document.getElementById("fTo").value,
        factor: parseFloat(document.getElementById("fVal").value),
      }),
    });
    if (res.ok) { window.showToast("Factor saved"); loadOverview(); }
  });

  document.getElementById("hsForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/admin/hs-mapping", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mineral_id: document.getElementById("hsMin").value,
        hs_code: document.getElementById("hsCode").value,
        stage_form: document.getElementById("hsFormType").value,
      }),
    });
    if (res.ok) { window.showToast("HS mapping added"); loadOverview(); }
  });

  document.addEventListener("DOMContentLoaded", loadOverview);
})();
