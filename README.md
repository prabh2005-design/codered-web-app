# CloudDetect AI — Incident Investigation Agent

**CODERED '26 · Niveus Solutions Track (PS 02)**

**CloudDetect AI** is a self-contained, zero-hallucination AI incident investigation MVP for cloud-native microservice environments. It pairs raw observability telemetry (Prometheus metrics, OTel/Kubelet logs, and Jaeger traces) with a deterministic **Citation Validator** and a **Human Approval Audit Log** so engineers only approve and execute fixes backed by verified evidence.

## Project Files
- `app.py` — Single-file Python 3.13 + Streamlit dark-mode SRE dashboard
- `requirements.txt` — Python dependency (`streamlit`)
- `index.html`, `style.css`, `script.js` — Standalone static HTML5/CSS3/JS version (zero dependencies; works directly in any browser or on GitHub Pages)

## Option 1: Run the Streamlit App (`app.py`)
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Option 2: Open the Standalone Web Dashboard
Open [index.html](./index.html) directly in any modern browser (Chrome, Edge, Firefox, or Safari), or serve the folder on GitHub Pages.

## Demo Flow
1. Select an incident scenario (**Payment Service Timeout** or **Order Service Crash**).
2. Click **🚀 Run AI Root-Cause Investigation** to run a clean citation-verified investigation and approve/reject the `kubectl` remediation command.
3. Check **Simulate Hallucinated Claim (Test Validator)** and re-run to observe the validator block fake citation `[E14]` and lock the **Approve** button.
