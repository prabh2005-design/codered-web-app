"use strict";

const SCENARIOS = {
  "payment-timeout": {
    name: "Payment Service Timeout (DB Pool Full)",
    alertBanner: "🚨 HTTP 500 Spike (42% error rate) on /api/v1/checkout",
    evidence: [
      {
        id: "E1",
        source: "METRIC (Prometheus)",
        detail: "db_active_connections = 100 / 100 (Pool Exhausted)",
      },
      {
        id: "E2",
        source: "LOG (OTel Collector)",
        detail: "HikariPool-1 Connection timed out after 5000ms",
      },
      {
        id: "E3",
        source: "TRACE (Jaeger)",
        detail: "trace-7f3a Order -> Payment -> Postgres [TIMEOUT 5004ms]",
      },
    ],
    rootCause:
      "PostgreSQL connection pool hit 100/100 limit due to idle transactions (proven by E1, E2, E3).",
    recommendedFix:
      "kubectl exec deploy/payment-service -- psql -c \"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction';\"",
    hallucinatedClaim:
      "Redis session cluster failover triggered retry storm across checkout pods (cited as [E14]).",
  },
  "order-oom": {
    name: "Order Service Crash (Out of Memory)",
    alertBanner: "🚨 Pod CrashLoopBackOff (Exit Code 137) on order-service",
    evidence: [
      {
        id: "E1",
        source: "METRIC (Prometheus)",
        detail: "container_memory = 2.04 GB / 2.00 GB limit",
      },
      {
        id: "E2",
        source: "LOG (Kubelet)",
        detail: "OOMKilled - Container exceeded memory limit (2048Mi)",
      },
      {
        id: "E3",
        source: "TRACE (Jaeger)",
        detail: "trace-9a1c POST /bulk-export loaded 450,000 rows into heap",
      },
    ],
    rootCause:
      "Unbounded /bulk-export endpoint loaded 450k rows into RAM, triggering OOMKill (proven by E1, E2, E3).",
    recommendedFix:
      "kubectl rollout undo deployment/order-service --to-revision=14",
    hallucinatedClaim:
      "Node disk pressure evicted order-service ephemeral volume during snapshot sync (cited as [E14]).",
  },
};

const scenarioSelect = document.getElementById("scenario-select");
const alertBannerEl = document.getElementById("alert-banner");
const evidenceGridEl = document.getElementById("evidence-grid");

const runInvestigationBtn = document.getElementById("run-investigation-btn");
const hallucinationCheckbox = document.getElementById("hallucination-checkbox");
const validatorBannerEl = document.getElementById("validator-banner");
const analysisOutputEl = document.getElementById("analysis-output");
const rootCauseTextEl = document.getElementById("root-cause-text");
const fixCommandTextEl = document.getElementById("fix-command-text");
const blockedOutputEl = document.getElementById("blocked-output");
const blockedClaimTextEl = document.getElementById("blocked-claim-text");

const approveBtn = document.getElementById("approve-btn");
const rejectBtn = document.getElementById("reject-btn");

const auditLogBodyEl = document.getElementById("audit-log-body");
const auditCountEl = document.getElementById("audit-count");

let auditEntryCount = 0;

/**
 * Render the active incident's alert banner and raw evidence cards.
 */
function renderScenario(scenarioKey) {
  const scenario = SCENARIOS[scenarioKey];
  if (!scenario) return;

  alertBannerEl.textContent = scenario.alertBanner;
  evidenceGridEl.replaceChildren();

  scenario.evidence.forEach((item) => {
    const card = document.createElement("article");
    card.className = "evidence-card";

    const tag = document.createElement("div");
    tag.className = "evidence-tag";

    const idBadge = document.createElement("span");
    idBadge.className = "evidence-id";
    idBadge.textContent = `[${item.id}]`;

    const sourceLabel = document.createElement("span");
    sourceLabel.textContent = item.source;

    tag.append(idBadge, sourceLabel);

    const value = document.createElement("p");
    value.className = "evidence-value";
    value.textContent = item.detail;

    card.append(tag, value);
    evidenceGridEl.appendChild(card);
  });

  resetInvestigationState();
}

/**
 * Clear previous validator results and lock execution buttons on scenario switch.
 */
function resetInvestigationState() {
  validatorBannerEl.className = "validator-banner hidden";
  validatorBannerEl.textContent = "";

  analysisOutputEl.classList.add("hidden");
  blockedOutputEl.classList.add("hidden");
  rootCauseTextEl.textContent = "";
  fixCommandTextEl.textContent = "";
  blockedClaimTextEl.textContent = "";

  approveBtn.disabled = true;
  rejectBtn.disabled = true;
}

/**
 * Verify that every cited evidence ID in the AI claim exists in captured raw telemetry.
 */
function validateCitations(claimText, rawEvidence) {
  const validIds = new Set(rawEvidence.map((item) => item.id));
  const matches = claimText.match(/\bE\d+\b/g) || [];
  const uniqueCited = [...new Set(matches)];
  const missing = uniqueCited.filter((id) => !validIds.has(id));

  return {
    passed: missing.length === 0 && uniqueCited.length > 0,
    verifiedCount: uniqueCited.length - missing.length,
    totalCount: uniqueCited.length,
    missingIds: missing,
  };
}

/**
 * Execute simulated AI root-cause investigation and run deterministic citation validation.
 */
function handleRunInvestigation() {
  const scenario = SCENARIOS[scenarioSelect.value];
  if (!scenario) return;

  const simulateHallucination = hallucinationCheckbox.checked;
  const candidateClaim = simulateHallucination
    ? scenario.hallucinatedClaim
    : scenario.rootCause;

  const validation = validateCitations(candidateClaim, scenario.evidence);

  if (validation.passed) {
    validatorBannerEl.className = "validator-banner passed";
    validatorBannerEl.textContent = `✅ CITATION VALIDATOR PASSED (${validation.verifiedCount}/${validation.totalCount} claims verified against raw telemetry)`;

    rootCauseTextEl.textContent = scenario.rootCause;
    fixCommandTextEl.textContent = scenario.recommendedFix;
    analysisOutputEl.classList.remove("hidden");
    blockedOutputEl.classList.add("hidden");

    approveBtn.disabled = false;
    rejectBtn.disabled = false;
  } else {
    const missingLabel = validation.missingIds.map((id) => `[${id}]`).join(", ");
    validatorBannerEl.className = "validator-banner blocked";
    validatorBannerEl.textContent = `🛑 CITATION VALIDATOR BLOCKED OUTPUT — Fake citation ${missingLabel} not found in raw telemetry`;

    blockedClaimTextEl.textContent = candidateClaim;
    blockedOutputEl.classList.remove("hidden");
    analysisOutputEl.classList.add("hidden");

    approveBtn.disabled = true;
    rejectBtn.disabled = true;
  }
}

/**
 * Append an immutable decision entry to the Human Approval Audit Log table.
 */
function appendAuditEntry(decisionType) {
  const scenario = SCENARIOS[scenarioSelect.value];
  if (!scenario) return;

  const emptyRow = document.getElementById("audit-empty-row");
  if (emptyRow) {
    emptyRow.remove();
  }

  const row = document.createElement("tr");

  const timeCell = document.createElement("td");
  timeCell.textContent = new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  const scenarioCell = document.createElement("td");
  scenarioCell.textContent = scenario.name;

  const decisionCell = document.createElement("td");
  const pill = document.createElement("span");
  const isApproved = decisionType === "APPROVED";
  pill.className = `decision-pill ${isApproved ? "approved" : "rejected"}`;
  pill.textContent = decisionType;
  decisionCell.appendChild(pill);

  const actionCell = document.createElement("td");
  actionCell.className = "action-cell";
  actionCell.textContent = isApproved
    ? scenario.recommendedFix
    : `Blocked remediation: ${scenario.recommendedFix}`;

  row.append(timeCell, scenarioCell, decisionCell, actionCell);
  auditLogBodyEl.prepend(row);

  auditEntryCount += 1;
  auditCountEl.textContent = `${auditEntryCount} ${auditEntryCount === 1 ? "entry" : "entries"}`;

  // Lock buttons after recording decision for this investigation run
  approveBtn.disabled = true;
  rejectBtn.disabled = true;
}

scenarioSelect.addEventListener("change", (event) => {
  renderScenario(event.target.value);
});

runInvestigationBtn.addEventListener("click", handleRunInvestigation);
approveBtn.addEventListener("click", () => appendAuditEntry("APPROVED"));
rejectBtn.addEventListener("click", () => appendAuditEntry("REJECTED"));

// Initialize default scenario on load
renderScenario(scenarioSelect.value);
