from __future__ import annotations

from datetime import datetime
import html
import re
import streamlit as st

st.set_page_config(
    page_title="CloudDetect AI — Incident Investigation Agent",
    page_icon="🔍",
    layout="wide",
)

SCENARIOS: dict[str, dict] = {
    "Scenario 1: Payment Service Timeout (DB Pool Full)": {
        "name": "Payment Service Timeout (DB Pool Full)",
        "alert_banner": "🚨 HTTP 500 Spike (42% error rate) on /api/v1/checkout",
        "evidence": [
            {
                "id": "E1",
                "source": "METRIC (Prometheus)",
                "detail": "db_active_connections = 100 / 100 (Pool Exhausted)",
            },
            {
                "id": "E2",
                "source": "LOG (OTel Collector)",
                "detail": "HikariPool-1 Connection timed out after 5000ms",
            },
            {
                "id": "E3",
                "source": "TRACE (Jaeger)",
                "detail": "trace-7f3a Order -> Payment -> Postgres [TIMEOUT 5004ms]",
            },
        ],
        "root_cause": (
            "PostgreSQL connection pool hit 100/100 limit due to idle transactions "
            "(proven by E1, E2, E3)."
        ),
        "recommended_fix": (
            'kubectl exec deploy/payment-service -- psql -c '
            '"SELECT pg_terminate_backend(pid) FROM pg_stat_activity '
            "WHERE state = 'idle in transaction';\""
        ),
        "hallucinated_claim": (
            "Redis session cluster failover triggered a retry storm across checkout pods "
            "(cited as [E14])."
        ),
    },
    "Scenario 2: Order Service Crash (Out of Memory)": {
        "name": "Order Service Crash (Out of Memory)",
        "alert_banner": "🚨 Pod CrashLoopBackOff (Exit Code 137) on order-service",
        "evidence": [
            {
                "id": "E1",
                "source": "METRIC (Prometheus)",
                "detail": "container_memory = 2.04 GB / 2.00 GB limit",
            },
            {
                "id": "E2",
                "source": "LOG (Kubelet)",
                "detail": "OOMKilled - Container exceeded memory limit (2048Mi)",
            },
            {
                "id": "E3",
                "source": "TRACE (Jaeger)",
                "detail": "trace-9a1c POST /bulk-export loaded 450,000 rows into heap",
            },
        ],
        "root_cause": (
            "Unbounded /bulk-export endpoint loaded 450k rows into RAM, triggering "
            "OOMKill (proven by E1, E2, E3)."
        ),
        "recommended_fix": "kubectl rollout undo deployment/order-service --to-revision=14",
        "hallucinated_claim": (
            "Node disk pressure evicted order-service ephemeral volume during snapshot sync "
            "(cited as [E14])."
        ),
    },
}


def validate_citations(claim_text: str, raw_evidence: list[dict[str, str]]) -> dict:
    """Deterministically verify that every cited evidence tag exists in raw telemetry."""
    valid_ids = {item["id"] for item in raw_evidence}
    cited_ids = list(dict.fromkeys(re.findall(r"\bE\d+\b", claim_text)))
    missing_ids = [cid for cid in cited_ids if cid not in valid_ids]
    verified_count = len(cited_ids) - len(missing_ids)

    return {
        "passed": len(missing_ids) == 0 and len(cited_ids) > 0,
        "verified_count": verified_count,
        "total_count": len(cited_ids),
        "missing_ids": missing_ids,
    }


def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background:
                radial-gradient(circle at 15% 0%, rgba(59, 130, 246, 0.14), transparent 38%),
                radial-gradient(circle at 85% 8%, rgba(34, 211, 238, 0.09), transparent 34%),
                #0b0f17;
            color: #e6edf7;
        }
        .block-container {
            max-width: 1120px;
            padding-top: 2rem;
            padding-bottom: 3rem;
        }
        .cd-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 16px;
            padding: 22px 24px;
            margin-bottom: 20px;
            background: linear-gradient(135deg, rgba(23, 32, 51, 0.96), rgba(17, 24, 39, 0.96));
            border: 1px solid #25324a;
            border-radius: 14px;
            box-shadow: 0 12px 28px rgba(0, 0, 0, 0.35);
        }
        .cd-badge {
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            color: #22d3ee;
            background: rgba(34, 211, 238, 0.1);
            border: 1px solid rgba(34, 211, 238, 0.3);
            padding: 3px 10px;
            border-radius: 999px;
            margin-bottom: 8px;
        }
        .cd-title {
            margin: 0 0 6px 0;
            font-size: 1.6rem;
            font-weight: 700;
            color: #e6edf7;
            letter-spacing: -0.02em;
        }
        .cd-subtitle {
            margin: 0;
            font-size: 0.95rem;
            color: #9fb0c9;
        }
        .cd-status-pill {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 7px 14px;
            background: rgba(16, 185, 129, 0.12);
            border: 1px solid rgba(16, 185, 129, 0.45);
            border-radius: 999px;
            color: #34d399;
            font-size: 0.82rem;
            font-weight: 600;
            white-space: nowrap;
        }
        .cd-status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #34d399;
            box-shadow: 0 0 8px #34d399;
        }
        .cd-section-title {
            font-size: 1.08rem;
            font-weight: 650;
            color: #e6edf7;
            margin: 14px 0 4px 0;
        }
        .cd-section-desc {
            font-size: 0.88rem;
            color: #9fb0c9;
            margin: 0 0 12px 0;
        }
        .cd-alert-banner {
            padding: 13px 16px;
            border-radius: 10px;
            background: rgba(239, 68, 68, 0.12);
            border: 1px solid rgba(239, 68, 68, 0.48);
            color: #fecaca;
            font-weight: 600;
            font-size: 0.96rem;
            margin: 10px 0 14px 0;
        }
        .cd-evidence-card {
            background: #172033;
            border: 1px solid #25324a;
            border-radius: 10px;
            padding: 14px 16px;
            min-height: 118px;
        }
        .cd-evidence-tag {
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            color: #22d3ee;
            margin-bottom: 10px;
        }
        .cd-evidence-id {
            background: rgba(59, 130, 246, 0.2);
            color: #93c5fd;
            border: 1px solid rgba(59, 130, 246, 0.4);
            border-radius: 6px;
            padding: 2px 7px;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        }
        .cd-evidence-detail {
            margin: 0;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
            font-size: 0.84rem;
            color: #e6edf7;
            background: #090d14;
            border: 1px solid rgba(255, 255, 255, 0.06);
            border-radius: 8px;
            padding: 10px 12px;
            word-break: break-word;
        }
        .cd-validator-passed {
            padding: 13px 16px;
            border-radius: 10px;
            background: rgba(16, 185, 129, 0.12);
            border: 1px solid rgba(16, 185, 129, 0.45);
            color: #34d399;
            font-weight: 650;
            font-size: 0.94rem;
            margin: 12px 0;
        }
        .cd-validator-blocked {
            padding: 13px 16px;
            border-radius: 10px;
            background: rgba(239, 68, 68, 0.12);
            border: 1px solid rgba(239, 68, 68, 0.48);
            color: #f87171;
            font-weight: 650;
            font-size: 0.94rem;
            margin: 12px 0;
        }
        .cd-analysis-box {
            background: #172033;
            border: 1px solid #25324a;
            border-radius: 10px;
            padding: 16px 18px;
            margin-bottom: 14px;
        }
        .cd-blocked-box {
            background: rgba(239, 68, 68, 0.06);
            border: 1px solid rgba(239, 68, 68, 0.45);
            border-radius: 10px;
            padding: 16px 18px;
            margin-bottom: 14px;
            color: #fecaca;
        }
        .cd-block-label {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: #6e819f;
            margin-bottom: 6px;
        }
        .cd-cmd {
            background: #090d14;
            border: 1px solid #25324a;
            border-radius: 8px;
            padding: 12px 14px;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
            font-size: 0.85rem;
            color: #7dd3fc;
            overflow-x: auto;
            white-space: pre-wrap;
            word-break: break-word;
            margin-top: 6px;
        }
        .cd-table-wrap {
            border: 1px solid #25324a;
            border-radius: 10px;
            overflow-x: auto;
            background: #111827;
        }
        .cd-table {
            width: 100%;
            border-collapse: collapse;
            text-align: left;
            font-size: 0.88rem;
        }
        .cd-table th {
            background: #172033;
            color: #9fb0c9;
            font-size: 0.76rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            padding: 12px 14px;
            border-bottom: 1px solid #25324a;
        }
        .cd-table td {
            padding: 12px 14px;
            border-bottom: 1px solid #25324a;
            color: #e6edf7;
            vertical-align: top;
        }
        .cd-table tr:last-child td {
            border-bottom: none;
        }
        .cd-pill-approved {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 700;
            background: rgba(16, 185, 129, 0.14);
            border: 1px solid rgba(16, 185, 129, 0.45);
            color: #34d399;
        }
        .cd-pill-rejected {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 700;
            background: rgba(239, 68, 68, 0.14);
            border: 1px solid rgba(239, 68, 68, 0.45);
            color: #f87171;
        }
        .cd-action-code {
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
            font-size: 0.82rem;
            color: #9fb0c9;
            word-break: break-word;
        }
        .cd-empty {
            text-align: center;
            color: #6e819f !important;
            padding: 20px !important;
        }
        div.stButton > button {
            border-radius: 10px;
            font-weight: 600;
            border: 1px solid #334666;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_session_state() -> None:
    if "audit_log" not in st.session_state:
        st.session_state.audit_log = []
    if "investigation_result" not in st.session_state:
        st.session_state.investigation_result = None
    if "last_scenario" not in st.session_state:
        st.session_state.last_scenario = None
    if "decision_recorded" not in st.session_state:
        st.session_state.decision_recorded = False


def record_decision(scenario_name: str, decision: str, command: str) -> None:
    action_text = command if decision == "APPROVED" else f"Blocked remediation: {command}"
    st.session_state.audit_log.insert(
        0,
        {
            "Time": datetime.now().strftime("%H:%M:%S"),
            "Scenario": scenario_name,
            "Decision": decision,
            "Action": action_text,
        },
    )
    st.session_state.decision_recorded = True


def main() -> None:
    inject_custom_css()
    init_session_state()

    # Header & Branding
    st.markdown(
        """
        <div class="cd-header">
          <div>
            <div class="cd-badge">LIVE TELEMETRY · ZERO-HALLUCINATION GUARD</div>
            <h1 class="cd-title">🔍 CloudDetect AI — Incident Investigation Agent</h1>
            <p class="cd-subtitle">CODERED '26 · Niveus Solutions Track (PS 02) · Evidence-Cited Root Cause Analysis</p>
          </div>
          <div class="cd-status-pill">
            <span class="cd-status-dot"></span>
            <span>Validator Active</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 1. Reproducible Incident Scenarios
    st.markdown(
        '<div class="cd-section-title">1. Active Incident &amp; Raw Telemetry</div>'
        '<div class="cd-section-desc">Select a microservice incident to inspect Prometheus, OTel/Kubelet, and Jaeger evidence.</div>',
        unsafe_allow_html=True,
    )

    selected_label = st.selectbox(
        "Incident Scenario",
        options=list(SCENARIOS.keys()),
        key="scenario_selector",
    )
    scenario = SCENARIOS[selected_label]

    if st.session_state.last_scenario != selected_label:
        st.session_state.last_scenario = selected_label
        st.session_state.investigation_result = None
        st.session_state.decision_recorded = False

    st.markdown(
        f'<div class="cd-alert-banner">{html.escape(scenario["alert_banner"])}</div>',
        unsafe_allow_html=True,
    )

    cols = st.columns(3)
    for idx, item in enumerate(scenario["evidence"]):
        with cols[idx]:
            st.markdown(
                f"""
                <div class="cd-evidence-card">
                  <div class="cd-evidence-tag">
                    <span class="cd-evidence-id">[{html.escape(item["id"])}]</span>
                    <span>{html.escape(item["source"])}</span>
                  </div>
                  <p class="cd-evidence-detail">{html.escape(item["detail"])}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # 2. Interactive AI Investigation & Citation Validator
    st.markdown(
        '<div class="cd-section-title" style="margin-top: 24px;">2. AI Root-Cause Investigation &amp; Citation Validator</div>'
        '<div class="cd-section-desc">Every AI claim is deterministically checked against captured raw telemetry tags before human approval.</div>',
        unsafe_allow_html=True,
    )

    ctrl_col1, ctrl_col2 = st.columns([1.3, 2])
    with ctrl_col1:
        run_clicked = st.button(
            "🚀 Run AI Root-Cause Investigation",
            type="primary",
            use_container_width=True,
        )
    with ctrl_col2:
        simulate_hallucination = st.checkbox(
            "Simulate Hallucinated Claim (Test Validator)",
            value=False,
        )

    if run_clicked:
        candidate_claim = (
            scenario["hallucinated_claim"]
            if simulate_hallucination
            else scenario["root_cause"]
        )
        validation = validate_citations(candidate_claim, scenario["evidence"])
        st.session_state.investigation_result = {
            "passed": validation["passed"],
            "verified_count": validation["verified_count"],
            "total_count": validation["total_count"],
            "missing_ids": validation["missing_ids"],
            "claim": candidate_claim,
            "fix": scenario["recommended_fix"],
        }
        st.session_state.decision_recorded = False

    result = st.session_state.investigation_result
    can_act = False

    if result is not None:
        if result["passed"]:
            st.markdown(
                f'<div class="cd-validator-passed">✅ CITATION VALIDATOR PASSED '
                f'({result["verified_count"]}/{result["total_count"]} claims verified against raw telemetry)</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f"""
                <div class="cd-analysis-box">
                  <div class="cd-block-label">Verified Root Cause</div>
                  <div style="margin-bottom: 14px;">{html.escape(result["claim"])}</div>
                  <div class="cd-block-label">Recommended Remediation Command</div>
                  <div class="cd-cmd">{html.escape(result["fix"])}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            can_act = not st.session_state.decision_recorded
        else:
            missing_label = ", ".join(f"[{mid}]" for mid in result["missing_ids"])
            st.markdown(
                f'<div class="cd-validator-blocked">🛑 CITATION VALIDATOR BLOCKED OUTPUT — '
                f'Fake citation {html.escape(missing_label)} not found in raw telemetry</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f"""
                <div class="cd-blocked-box">
                  <div class="cd-block-label">Quarantined AI Draft (Blocked from Execution)</div>
                  <div>{html.escape(result["claim"])}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    btn_col1, btn_col2, _ = st.columns([1.2, 1.0, 2.2])
    with btn_col1:
        if st.button(
            "👍 Approve & Execute Fix",
            disabled=not can_act,
            use_container_width=True,
        ):
            record_decision(scenario["name"], "APPROVED", scenario["recommended_fix"])
            st.rerun()

    with btn_col2:
        if st.button(
            "❌ Reject Fix",
            disabled=not can_act,
            use_container_width=True,
        ):
            record_decision(scenario["name"], "REJECTED", scenario["recommended_fix"])
            st.rerun()

    # 3. Human-in-the-Loop Approval Audit Log
    entry_count = len(st.session_state.audit_log)
    st.markdown(
        f'<div class="cd-section-title" style="margin-top: 24px;">3. Human Approval Audit Log '
        f'<span style="font-size:0.8rem;color:#9fb0c9;font-weight:500;">({entry_count} '
        f'{"entry" if entry_count == 1 else "entries"})</span></div>'
        '<div class="cd-section-desc">Human-in-the-loop (HITL) execution ledger for all approved and rejected remediation actions.</div>',
        unsafe_allow_html=True,
    )

    if entry_count == 0:
        rows_html = (
            '<tr><td colspan="4" class="cd-empty">'
            "No remediation decisions recorded yet. Run an investigation and approve or reject the fix."
            "</td></tr>"
        )
    else:
        row_items = []
        for entry in st.session_state.audit_log:
            pill_cls = "cd-pill-approved" if entry["Decision"] == "APPROVED" else "cd-pill-rejected"
            row_items.append(
                "<tr>"
                f"<td>{html.escape(entry['Time'])}</td>"
                f"<td>{html.escape(entry['Scenario'])}</td>"
                f'<td><span class="{pill_cls}">{html.escape(entry["Decision"])}</span></td>'
                f'<td class="cd-action-code">{html.escape(entry["Action"])}</td>'
                "</tr>"
            )
        rows_html = "".join(row_items)

    st.markdown(
        f"""
        <div class="cd-table-wrap">
          <table class="cd-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Scenario</th>
                <th>Decision</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {rows_html}
            </tbody>
          </table>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
