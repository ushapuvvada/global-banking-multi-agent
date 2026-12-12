# Global Banking Platform — Multi-Agent Concierge & Compliance Desk

A **Streamlit + LangGraph** multi-agent application powered by **Groq (`openai/gpt-oss-120b`)** for **Consumer Banking → Global Banking Platform**.

## Multi-Agent Architecture

- **Orchestrator-Worker (`Send` parallel fan-out):** Decomposes complex cross-border customer requests and dispatches only the relevant specialist desks concurrently.
- **4 Tool-Scoped Specialist Agents:**
  1. `fx_remittance`: Live-simulated FX quotes, SWIFT/SEPA wire tracking, corridor fees & LRS/local rail rules.
  2. `compliance_kyc`: KYC status, annual cross-border limit checks, AML/sanctions corridor screening.
  3. `cards_travel`: International card blocks, travel notices, DCC fee refund eligibility.
  4. `multicurrency_accounts`: Multi-currency wallet balances & tier-based fee waivers.
- **Maker-Checker Reflection Loop:** The **Synthesizer (Maker)** drafts the customer resolution and operations summary, and the **Compliance Checker** audits it against raw specialist outputs and regulatory holds before final delivery.

## Run Locally

```bash
streamlit run app.py
```

API keys are loaded from `.streamlit/secrets.toml` (for Streamlit / Streamlit Cloud) or `.env` (for local scripts).

