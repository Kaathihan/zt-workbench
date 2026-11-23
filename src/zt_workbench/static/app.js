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

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "className") {
      node.className = v;
    } else if (k === "textContent") {
      node.textContent = v;
    } else if (k === "value") {
      node.value = v;
    } else if (k === "dataset" && typeof v === "object") {
      for (const [dk, dv] of Object.entries(v)) {
        node.dataset[dk] = dv;
      }
    } else if (k.startsWith("on") && typeof v === "function") {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else {
      node.setAttribute(k, String(v));
    }
  }
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (typeof child === "string" || typeof child === "number") {
      node.appendChild(document.createTextNode(String(child)));
    } else {
      node.appendChild(child);
    }
  }
  return node;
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
  els.inputPlaybook.replaceChildren(
    ...state.playbooks.map((pb) => el("option", { value: pb.playbook_id }, pb.title))
  );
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
    els.runsList.replaceChildren(
      el("div", { className: "card empty-state" }, "No workflow runs match this filter.")
    );
    return;
  }
  els.runsList.replaceChildren(
    ...state.runs.map((run) => {
      const activeClass = run.id === state.selectedRunId ? "active" : "";
      return el(
        "div",
        {
          className: `run-card ${activeClass}`.trim(),
          dataset: { runId: run.id },
          onClick: () => selectRun(run.id),
        },
        el(
          "div",
          { className: "run-card-top" },
          el("span", { className: "mono-tag" }, run.id),
          el("span", { className: `status-pill status-${run.status}` }, formatStatus(run.status))
        ),
        el("div", { className: "run-card-title" }, run.playbook_title),
        el("div", { className: "run-card-target" }, run.target)
      );
    })
  );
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

  els.stepsContainer.replaceChildren(
    ...run.steps.map((step, idx) => {
      const isCurrent = !isTerminal && idx === firstPendingIdx;
      const cardClasses = ["step-card"];
      if (step.status === "completed") cardClasses.push("step-done");
      if (isCurrent) cardClasses.push("step-active");
      if (step.status === "awaiting_approval" || (isCurrent && step.requires_approval)) {
        cardClasses.push("step-gate");
      }

      let metaNode = null;
      if (step.operator || step.notes || step.approved_by) {
        const metaChildren = [];
        const addMeta = (label, value) => {
          if (metaChildren.length > 0) {
            metaChildren.push(" \u00b7 ");
          }
          metaChildren.push(el("strong", {}, label), ` ${value}`);
        };
        if (step.operator) addMeta("Operator:", step.operator);
        if (step.approved_by) {
          addMeta("Approved By:", `${step.approved_by} (${step.approval_reason || ""})`);
        }
        if (step.notes) addMeta("Notes:", step.notes);
        metaNode = el("div", { className: "step-audit-note" }, ...metaChildren);
      }

      let actionNode = null;
      if (isCurrent && step.status === "pending") {
        const btnLabel = step.requires_approval ? "Request Approval Gate" : "Execute Step";
        const opInput = el("input", {
          type: "text",
          className: "js-operator",
          placeholder: "Operator (e.g. secops@acme.example)",
          value: run.initiated_by,
        });
        const notesInput = el("input", {
          type: "text",
          className: "js-notes",
          placeholder: "Execution notes (optional)",
        });
        const execBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn-primary js-exec-btn",
            onClick: async () => {
              try {
                await api(
                  `/api/runs/${encodeURIComponent(run.id)}/steps/${encodeURIComponent(step.step_id)}/execute`,
                  {
                    method: "POST",
                    body: JSON.stringify({
                      operator: opInput.value.trim(),
                      notes: notesInput.value.trim(),
                    }),
                  }
                );
                showToast("Step updated.");
                await loadRuns();
              } catch (err) {
                showToast(err.message, true);
              }
            },
          },
          btnLabel
        );
        actionNode = el("div", { className: "step-actions" }, opInput, notesInput, execBtn);
      } else if (isCurrent && step.status === "awaiting_approval") {
        const approverInput = el("input", {
          type: "text",
          className: "js-approver",
          placeholder: "Approving Operator (e.g. secops-lead@acme.example)",
        });
        const reasonInput = el("input", {
          type: "text",
          className: "js-reason",
          placeholder: "Explicit justification / ticket verification reason",
        });
        const approveBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn-warn js-approve-btn",
            onClick: async () => {
              try {
                await api(
                  `/api/runs/${encodeURIComponent(run.id)}/steps/${encodeURIComponent(step.step_id)}/approve`,
                  {
                    method: "POST",
                    body: JSON.stringify({
                      operator: approverInput.value.trim(),
                      reason: reasonInput.value.trim(),
                    }),
                  }
                );
                showToast("Approval gate signed off and executed.");
                await loadRuns();
              } catch (err) {
                showToast(err.message, true);
              }
            },
          },
          "Approve & Execute"
        );
        const rejectBtn = el(
          "button",
          {
            type: "button",
            className: "btn btn-danger js-reject-btn",
            onClick: async () => {
              try {
                await api(
                  `/api/runs/${encodeURIComponent(run.id)}/steps/${encodeURIComponent(step.step_id)}/reject`,
                  {
                    method: "POST",
                    body: JSON.stringify({
                      operator: approverInput.value.trim(),
                      reason: reasonInput.value.trim(),
                    }),
                  }
                );
                showToast("Step rejected and run aborted.");
                await loadRuns();
              } catch (err) {
                showToast(err.message, true);
              }
            },
          },
          "Reject & Abort Run"
        );
        actionNode = el(
          "div",
          { className: "approval-panel" },
          el("div", { className: "approval-panel-title" }, "HUMAN-IN-THE-LOOP APPROVAL GATE REQUIRED"),
          el("div", { className: "approval-inputs" }, approverInput, reasonInput),
          el("div", { className: "step-actions" }, approveBtn, rejectBtn)
        );
      }

      return el(
        "div",
        { className: cardClasses.join(" ") },
        el(
          "div",
          { className: "step-top" },
          el(
            "div",
            { className: "step-title-row" },
            el("span", { className: "step-num" }, `#${step.step_index + 1}`),
            el("span", { className: "step-title" }, step.title),
            step.requires_approval ? el("span", { className: "gate-badge" }, "Approval Gate") : null
          ),
          el("span", { className: `status-pill status-${step.status}` }, formatStatus(step.status))
        ),
        el("p", { className: "step-desc" }, step.description),
        metaNode,
        actionNode
      );
    })
  );

  els.auditTbody.replaceChildren(
    ...auditEntries.map((entry) =>
      el(
        "tr",
        {},
        el("td", {}, String(entry.seq)),
        el("td", {}, entry.timestamp),
        el("td", {}, entry.actor),
        el("td", {}, el("code", {}, entry.action)),
        el("td", {}, entry.step_id || "—"),
        el(
          "td",
          {},
          el("code", {}, `${entry.prev_hash.slice(0, 8)} \u2192 ${entry.entry_hash.slice(0, 12)}`)
        )
      )
    )
  );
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
