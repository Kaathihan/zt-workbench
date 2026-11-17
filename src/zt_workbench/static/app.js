const state = {
  playbooks: [],
  runs: [],
  selectedRunId: null,
};

const els = {
  auditBadge: document.getElementById("audit-badge"),
  btnVerifyAudit: document.getElementById("btn-verify-audit"),
  btnNewRun: document.getElementById("btn-new-run"),
  statusFilter: document.getElementById("status-filter"),
  runsList: document.getElementById("runs-list"),
  emptyState: document.getElementById("empty-state"),
  runDetail: document.getElementById("run-detail"),
  detailRunId: document.getElementById("detail-run-id"),
  detailStatus: document.getElementById("detail-status"),
  detailPlaybookTitle: document.getElementById("detail-playbook-title"),
  detailTarget: document.getElementById("detail-target"),
  detailTicket: document.getElementById("detail-ticket"),
  detailInitiator: document.getElementById("detail-initiator"),
  detailCreated: document.getElementById("detail-created"),
  detailCompleted: document.getElementById("detail-completed"),
  detailProgress: document.getElementById("detail-progress"),
  btnExportMd: document.getElementById("btn-export-md"),
  btnExportHtml: document.getElementById("btn-export-html"),
  stepsContainer: document.getElementById("steps-container"),
  auditTbody: document.getElementById("audit-tbody"),
  modal: document.getElementById("new-run-modal"),
  modalBackdrop: document.getElementById("modal-backdrop"),
  btnCloseModal: document.getElementById("btn-close-modal"),
  btnCancelModal: document.getElementById("btn-cancel-modal"),
  newRunForm: document.getElementById("new-run-form"),
  inputPlaybook: document.getElementById("input-playbook"),
  playbookSummary: document.getElementById("playbook-summary"),
  inputTarget: document.getElementById("input-target"),
  inputInitiator: document.getElementById("input-initiator"),
  inputTicket: document.getElementById("input-ticket"),
  toast: document.getElementById("toast"),
};

function showToast(message, isError = false) {
  els.toast.textContent = message;
  els.toast.classList.toggle("toast-error", isError);
  els.toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => els.toast.classList.add("hidden"), 3500);
}

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatStatus(status) {
  return String(status || "").replace(/_/g, " ");
}

async function verifyAuditChain(announce = false) {
  try {
    const res = await api("/api/audit/verify");
    if (res.valid) {
      els.auditBadge.textContent = `Audit Chain Verified (${res.checked_entries} entries)`;
      els.auditBadge.className = "audit-badge audit-ok";
      if (announce) showToast(`Audit chain verified: ${res.checked_entries} entries intact.`);
    } else {
      els.auditBadge.textContent = `Audit Tamper Detected (seq ${res.broken_at_seq})`;
      els.auditBadge.className = "audit-badge audit-bad";
      if (announce) showToast(res.reason || "Audit chain verification failed!", true);
    }
  } catch (err) {
    els.auditBadge.textContent = "Audit Check Failed";
    els.auditBadge.className = "audit-badge audit-bad";
    if (announce) showToast(err.message, true);
  }
}

async function loadPlaybooks() {
  const data = await api("/api/playbooks");
  state.playbooks = data.playbooks || [];
  els.inputPlaybook.innerHTML = state.playbooks
    .map((pb) => `<option value="${escapeHtml(pb.playbook_id)}">${escapeHtml(pb.title)}</option>`)
    .join("");
  updatePlaybookSummary();
}

function updatePlaybookSummary() {
  const pb = state.playbooks.find((p) => p.playbook_id === els.inputPlaybook.value);
  els.playbookSummary.textContent = pb ? pb.summary : "";
}

async function loadRuns() {
  const status = els.statusFilter.value;
  const url = status ? `/api/runs?status=${encodeURIComponent(status)}` : "/api/runs";
  const data = await api(url);
  state.runs = data.runs || [];
  renderRunsList();

  if (!state.selectedRunId && state.runs.length > 0) {
    await selectRun(state.runs[0].id);
  } else if (state.selectedRunId) {
    const stillPresent = state.runs.some((r) => r.id === state.selectedRunId);
    if (stillPresent) {
      await selectRun(state.selectedRunId);
    } else if (state.runs.length > 0) {
      await selectRun(state.runs[0].id);
    } else {
      state.selectedRunId = null;
      els.runDetail.classList.add("hidden");
      els.emptyState.classList.remove("hidden");
    }
  }
}

function renderRunsList() {
  if (state.runs.length === 0) {
    els.runsList.innerHTML = `<div class="card empty-state">No workflow runs match this filter.</div>`;
    return;
  }
  els.runsList.innerHTML = state.runs
    .map((run) => {
      const activeClass = run.id === state.selectedRunId ? "active" : "";
      return `
        <div class="run-card ${activeClass}" data-run-id="${escapeHtml(run.id)}">
          <div class="run-card-top">
            <span class="mono-tag">${escapeHtml(run.id)}</span>
            <span class="status-pill status-${escapeHtml(run.status)}">${escapeHtml(formatStatus(run.status))}</span>
          </div>
          <div class="run-card-title">${escapeHtml(run.playbook_title)}</div>
          <div class="run-card-target">${escapeHtml(run.target)}</div>
        </div>
      `;
    })
    .join("");

  els.runsList.querySelectorAll(".run-card").forEach((card) => {
    card.addEventListener("click", () => selectRun(card.dataset.runId));
  });
}

async function selectRun(runId) {
  state.selectedRunId = runId;
  renderRunsList();
  const [{ run }, { entries }] = await Promise.all([
    api(`/api/runs/${encodeURIComponent(runId)}`),
    api(`/api/audit?run_id=${encodeURIComponent(runId)}&limit=200`),
  ]);
  renderRunDetail(run, entries || []);
  await verifyAuditChain(false);
}

function renderRunDetail(run, auditEntries) {
  els.emptyState.classList.add("hidden");
  els.runDetail.classList.remove("hidden");

  els.detailRunId.textContent = run.id;
  els.detailStatus.textContent = formatStatus(run.status);
  els.detailStatus.className = `status-pill status-${run.status}`;
  els.detailPlaybookTitle.textContent = run.playbook_title;
  els.detailTarget.textContent = `Target: ${run.target}`;
  els.detailTicket.textContent = run.ticket_ref || "N/A";
  els.detailInitiator.textContent = run.initiated_by;
  els.detailCreated.textContent = run.created_at;
  els.detailCompleted.textContent = run.completed_at || "In Progress";

  els.btnExportMd.href = `/api/runs/${encodeURIComponent(run.id)}/export?format=md`;
  els.btnExportHtml.href = `/api/runs/${encodeURIComponent(run.id)}/export?format=html`;

  const completedCount = run.steps.filter((s) => s.status === "completed").length;
  els.detailProgress.textContent = `${completedCount} / ${run.steps.length} steps completed`;

  const firstPendingIdx = run.steps.findIndex((s) => s.status !== "completed");
  const isTerminal = run.status === "completed" || run.status === "aborted";

  els.stepsContainer.innerHTML = run.steps
    .map((step, idx) => {
      const isCurrent = !isTerminal && idx === firstPendingIdx;
      const cardClasses = ["step-card"];
      if (step.status === "completed") cardClasses.push("step-done");
      if (isCurrent) cardClasses.push("step-active");
      if (step.status === "awaiting_approval" || (isCurrent && step.requires_approval)) {
        cardClasses.push("step-gate");
      }

      let metaHtml = "";
      if (step.operator || step.notes || step.approved_by) {
        const parts = [];
        if (step.operator) parts.push(`<strong>Operator:</strong> ${escapeHtml(step.operator)}`);
        if (step.approved_by) {
          parts.push(
            `<strong>Approved By:</strong> ${escapeHtml(step.approved_by)} (${escapeHtml(step.approval_reason || "")})`
          );
        }
        if (step.notes) parts.push(`<strong>Notes:</strong> ${escapeHtml(step.notes)}`);
        metaHtml = `<div class="step-audit-note">${parts.join(" &middot; ")}</div>`;
      }

      let actionHtml = "";
      if (isCurrent && step.status === "pending") {
        const btnLabel = step.requires_approval ? "Request Approval Gate" : "Execute Step";
        actionHtml = `
          <div class="step-actions">
            <input type="text" class="js-operator" placeholder="Operator (e.g. secops@acme.example)" value="${escapeHtml(run.initiated_by)}" />
            <input type="text" class="js-notes" placeholder="Execution notes (optional)" />
            <button type="button" class="btn btn-primary js-exec-btn" data-step-id="${escapeHtml(step.step_id)}">${btnLabel}</button>
          </div>
        `;
      } else if (isCurrent && step.status === "awaiting_approval") {
        actionHtml = `
          <div class="approval-panel">
            <div class="approval-panel-title">HUMAN-IN-THE-LOOP APPROVAL GATE REQUIRED</div>
            <div class="approval-inputs">
              <input type="text" class="js-approver" placeholder="Approving Operator (e.g. secops-lead@acme.example)" />
              <input type="text" class="js-reason" placeholder="Explicit justification / ticket verification reason" />
            </div>
            <div class="step-actions">
              <button type="button" class="btn btn-warn js-approve-btn" data-step-id="${escapeHtml(step.step_id)}">Approve &amp; Execute</button>
              <button type="button" class="btn btn-danger js-reject-btn" data-step-id="${escapeHtml(step.step_id)}">Reject &amp; Abort Run</button>
            </div>
          </div>
        `;
      }

      return `
        <div class="${cardClasses.join(" ")}">
          <div class="step-top">
            <div class="step-title-row">
              <span class="step-num">#${step.step_index + 1}</span>
              <span class="step-title">${escapeHtml(step.title)}</span>
              ${step.requires_approval ? '<span class="gate-badge">Approval Gate</span>' : ""}
            </div>
            <span class="status-pill status-${escapeHtml(step.status)}">${escapeHtml(formatStatus(step.status))}</span>
          </div>
          <p class="step-desc">${escapeHtml(step.description)}</p>
          ${metaHtml}
          ${actionHtml}
        </div>
      `;
    })
    .join("");

  els.stepsContainer.querySelectorAll(".js-exec-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".step-card");
      const operator = card.querySelector(".js-operator").value.trim();
      const notes = card.querySelector(".js-notes").value.trim();
      try {
        await api(`/api/runs/${encodeURIComponent(run.id)}/steps/${encodeURIComponent(btn.dataset.stepId)}/execute`, {
          method: "POST",
          body: JSON.stringify({ operator, notes }),
        });
        showToast("Step updated.");
        await loadRuns();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });

  els.stepsContainer.querySelectorAll(".js-approve-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".step-card");
      const operator = card.querySelector(".js-approver").value.trim();
      const reason = card.querySelector(".js-reason").value.trim();
      try {
        await api(`/api/runs/${encodeURIComponent(run.id)}/steps/${encodeURIComponent(btn.dataset.stepId)}/approve`, {
          method: "POST",
          body: JSON.stringify({ operator, reason }),
        });
        showToast("Approval gate signed off and executed.");
        await loadRuns();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });

  els.stepsContainer.querySelectorAll(".js-reject-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".step-card");
      const operator = card.querySelector(".js-approver").value.trim();
      const reason = card.querySelector(".js-reason").value.trim();
      try {
        await api(`/api/runs/${encodeURIComponent(run.id)}/steps/${encodeURIComponent(btn.dataset.stepId)}/reject`, {
          method: "POST",
          body: JSON.stringify({ operator, reason }),
        });
        showToast("Step rejected and run aborted.");
        await loadRuns();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });

  els.auditTbody.innerHTML = auditEntries
    .map(
      (entry) => `
        <tr>
          <td>${entry.seq}</td>
          <td>${escapeHtml(entry.timestamp)}</td>
          <td>${escapeHtml(entry.actor)}</td>
          <td><code>${escapeHtml(entry.action)}</code></td>
          <td>${escapeHtml(entry.step_id || "—")}</td>
          <td><code>${escapeHtml(entry.prev_hash.slice(0, 8))} &rarr; ${escapeHtml(entry.entry_hash.slice(0, 12))}</code></td>
        </tr>
      `
    )
    .join("");
}

function openModal() {
  els.modal.classList.remove("hidden");
  els.inputTarget.focus();
}

function closeModal() {
  els.modal.classList.add("hidden");
}

els.btnNewRun.addEventListener("click", openModal);
els.btnCloseModal.addEventListener("click", closeModal);
els.btnCancelModal.addEventListener("click", closeModal);
els.modalBackdrop.addEventListener("click", closeModal);
els.inputPlaybook.addEventListener("change", updatePlaybookSummary);
els.statusFilter.addEventListener("change", loadRuns);
els.btnVerifyAudit.addEventListener("click", () => verifyAuditChain(true));

els.newRunForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await api("/api/runs", {
      method: "POST",
      body: JSON.stringify({
        playbook_id: els.inputPlaybook.value,
        target: els.inputTarget.value.trim(),
        initiated_by: els.inputInitiator.value.trim(),
        ticket_ref: els.inputTicket.value.trim(),
      }),
    });
    closeModal();
    els.newRunForm.reset();
    updatePlaybookSummary();
    state.selectedRunId = data.run.id;
    showToast(`Started workflow ${data.run.id}`);
    await loadRuns();
  } catch (err) {
    showToast(err.message, true);
  }
});

(async function init() {
  await Promise.all([loadPlaybooks(), verifyAuditChain(false)]);
  await loadRuns();
})();
