"""
Streamlit App: Global Banking Platform — Multi-Agent Concierge & Compliance Desk
Powered by LangGraph + Groq (openai/gpt-oss-120b)
"""

import time
import streamlit as st

from graph import DESK_META, build_banking_graph
from models import GROQ_MODEL, which_provider
from tools import CUSTOMER_PROFILES

st.set_page_config(
    page_title="Global Banking Multi-Agent Desk",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle fintech styling
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    .hero-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 100%);
        color: #f8fafc;
        padding: 1.4rem 1.8rem;
        border-radius: 12px;
        margin-bottom: 1.2rem;
        border: 1px solid #334155;
    }
    .hero-card h1 { margin: 0 0 0.35rem 0; font-size: 1.7rem; color: #ffffff; }
    .hero-card p { margin: 0; color: #cbd5e1; font-size: 0.96rem; }
    .badge {
        display: inline-block;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-right: 0.4rem;
        background: rgba(56, 189, 248, 0.18);
        color: #7dd3fc;
        border: 1px solid rgba(56, 189, 248, 0.35);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

SCENARIOS = {
    "Wire Hold + UK Card Block + FX Quote (4 Desks)": (
        "I just landed in London and my card *4821 got declined at a hotel. "
        "Also, my wire SWF-2026-88412 is stuck — what's happening? "
        "Finally, I want to convert 15,000 USD to GBP right now: what rate do I get and do I have enough in my USD wallet?"
    ),
    "Cross-Border Tuition + LRS Tax + Fee Waiver": (
        "I need to send USD 32,000 from India to the UK for university tuition. "
        "Check my annual limit and compliance clearance, calculate all corridor fees/taxes, "
        "and tell me if my tier waives the wire fee."
    ),
    "Elevated-Risk Corridor + DCC Fee Refund": (
        "Please send USD 12,000 to Turkey for a property deposit and check if there are any compliance holds. "
        "Also, check if my recent $1,200 Dynamic Currency Conversion charge (TXN-9921) in France can be refunded."
    ),
    "Pending KYC + Limit Breach Escalation": (
        "I want to wire USD 10,000 to Germany today. Check my KYC status, remaining annual limit, "
        "and my EUR/USD wallet balances."
    ),
}


@st.cache_resource
def get_compiled_graph():
    return build_banking_graph()


def format_customer_context(profile: dict) -> str:
    wallets = ", ".join(f"{k}: {v:,.2f}" for k, v in profile["wallets"].items())
    return (
        f"Customer ID: {profile['customer_id']} | Name: {profile['name']} | "
        f"Tier: {profile['tier']} | Home Country: {profile['home_country']}\n"
        f"KYC Status: {profile['kyc_status']} | "
        f"Annual Cross-Border Limit: ${profile['annual_limit_usd']:,} "
        f"(Used: ${profile['annual_used_usd']:,})\n"
        f"Wallets: {wallets}\n"
        f"Card *{profile['card_last4']}: {profile['card_status']} | "
        f"Travel Notice: {profile['active_travel_notice']} | "
        f"Pending Wire: {profile['pending_wire']}"
    )


# ---------------------------------------------------------------------------
# Sidebar: Provider status & Customer 360 Context
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Global Banking Platform")
    provider = which_provider()
    if provider == "Groq":
        st.success(f"Connected: **Groq** (`{GROQ_MODEL}`)")
    elif provider == "DeepSeek":
        st.info("Connected: **DeepSeek** (`deepseek-chat`)")
    else:
        st.error("No API key found. Add `GROQ_API_KEY` to `.streamlit/secrets.toml`.")
        st.stop()

    selected_label = st.selectbox(
        "Active Customer Profile",
        list(CUSTOMER_PROFILES.keys()),
        index=0,
    )
    profile = CUSTOMER_PROFILES[selected_label]

    st.divider()
    st.subheader("Customer 360 Snapshot")
    st.caption(f"**Tier:** {profile['tier']}  \n**Home:** {profile['home_country']}")
    st.caption(f"**KYC:** {profile['kyc_status']}")

    used_pct = min(profile["annual_used_usd"] / profile["annual_limit_usd"], 1.0)
    st.progress(
        used_pct,
        text=f"Annual Limit: ${profile['annual_used_usd']:,} / ${profile['annual_limit_usd']:,}",
    )

    st.markdown("**Multi-Currency Wallets**")
    wallet_cols = st.columns(2)
    for idx, (ccy, bal) in enumerate(profile["wallets"].items()):
        wallet_cols[idx % 2].metric(ccy, f"{bal:,.0f}")

    st.caption(
        f"**Card *{profile['card_last4']}:** {profile['card_status']}  \n"
        f"**Pending Wire:** `{profile['pending_wire']}`"
    )

    st.divider()
    st.markdown("**Multi-Agent Pattern**")
    st.caption(
        "1. **Orchestrator** decomposes request\n"
        "2. **4 Specialists** run in parallel (`Send`)\n"
        "3. **Synthesizer** drafts resolution\n"
        "4. **Maker-Checker** audits compliance & numbers"
    )


# ---------------------------------------------------------------------------
# Main Header & Architecture Overview
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="hero-card">
        <div>
            <span class="badge">Consumer Banking</span>
            <span class="badge">Global Banking Platform</span>
            <span class="badge">Groq · openai/gpt-oss-120b</span>
        </div>
        <h1>Cross-Border Banking Concierge & Compliance Desk</h1>
        <p>
            Multi-agent resolution engine combining <b>Orchestrator-Worker parallel fan-out</b>,
            <b>tool-scoped specialist desks</b>, and a <b>Maker-Checker compliance reflection loop</b>.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.expander("View Multi-Agent Architecture & Why Multiple Agents Matter", expanded=False):
    col_a, col_b = st.columns([1.2, 1])
    with col_a:
        st.markdown(
            """
            ```
            START
              │
              ▼
            [Orchestrator] ──(parallel Send)──┐
              ├──► [FX & Remittance Desk]     │
              ├──► [Compliance & KYC Desk]    │
              ├──► [Global Cards & Travel]    │
              └──► [Multi-Currency Accounts]  │
                                              ▼
                                        [Synthesizer (Maker)]
                                              │
                                              ▼
                                    [Compliance Checker] ──(REVISE if needed)──┐
                                              │                                 │
                                           APPROVED ◄───────────────────────────┘
                                              │
                                              ▼
                                             END
            ```
            """
        )
    with col_b:
        st.markdown(
            """
            **Concrete Multi-Agent Benefits:**
            - **Parallel Speedup:** Independent checks (FX quote, KYC/sanctions, card status, wallet balances) execute concurrently via LangGraph `Send`.
            - **Strict Tool Isolation:** Compliance tools are isolated from FX/card action tools, preventing a single prompt from bypassing regulatory checks.
            - **Maker-Checker Safety:** Every draft is audited against raw specialist tool outputs so blocked/elevated-risk corridors or pending KYC holds are never promised as cleared.
            """
        )

# ---------------------------------------------------------------------------
# Request Input & Scenario Buttons
# ---------------------------------------------------------------------------
if "request_text" not in st.session_state:
    st.session_state.request_text = SCENARIOS["Wire Hold + UK Card Block + FX Quote (4 Desks)"]

st.subheader("1. Choose a Scenario or Enter a Global Banking Request")
btn_cols = st.columns(len(SCENARIOS))
for i, (name, text) in enumerate(SCENARIOS.items()):
    if btn_cols[i].button(name, use_container_width=True):
        st.session_state.request_text = text

request_input = st.text_area(
    "Customer Request",
    value=st.session_state.request_text,
    height=105,
    label_visibility="collapsed",
)

run_clicked = st.button("Run Multi-Agent Desk", type="primary", use_container_width=False)

# ---------------------------------------------------------------------------
# Execution & Live Trace
# ---------------------------------------------------------------------------
if run_clicked:
    if not request_input.strip():
        st.warning("Please enter a customer request.")
        st.stop()

    graph = get_compiled_graph()
    customer_ctx = format_customer_context(profile)

    initial_state = {
        "request": request_input.strip(),
        "customer_context": customer_ctx,
        "orchestrator_rationale": "",
        "tasks": [],
        "worker_results": [],
        "draft_response": "",
        "audit_status": "",
        "audit_notes": "",
        "revision_count": 0,
    }

    wall_start = time.perf_counter()
    final_state = dict(initial_state)

    with st.status("Running Global Banking Multi-Agent Pipeline...", expanded=True) as status:
        for update in graph.stream(initial_state, stream_mode="updates"):
            for node_name, node_output in update.items():
                if node_name == "orchestrator":
                    final_state.update(node_output)
                    desks = ", ".join(DESK_META[t["desk"]]["label"] for t in node_output["tasks"])
                    st.write(f"**Orchestrator** dispatched {len(node_output['tasks'])} specialists in parallel: `{desks}`")
                    st.caption(f"Rationale: {node_output['orchestrator_rationale']}")
                elif node_name == "specialist_worker":
                    new_workers = node_output.get("worker_results", [])
                    final_state["worker_results"].extend(new_workers)
                    for w in new_workers:
                        tools_str = ", ".join(w["tools_used"]) or "none"
                        st.write(
                            f"**{w['label']}** finished in `{w['elapsed_sec']}s` "
                            f"(tools: `{tools_str}`)"
                        )
                elif node_name == "synthesizer":
                    final_state.update(node_output)
                    rev = final_state.get("revision_count", 0)
                    st.write(
                        "**Synthesizer (Maker)** generated "
                        + (f"revised draft #{rev}." if rev > 0 else "initial resolution draft.")
                    )
                elif node_name == "compliance_checker":
                    final_state.update(node_output)
                    st.write(
                        f"**Compliance Checker** verdict: `{node_output['audit_status']}` — "
                        f"{node_output['audit_notes']}"
                    )

        wall_elapsed = round(time.perf_counter() - wall_start, 2)
        status.update(
            label=f"Completed in {wall_elapsed}s — Verdict: {final_state['audit_status']}",
            state="complete",
            expanded=False,
        )

    # Metrics Row
    worker_sum = round(sum(w["elapsed_sec"] for w in final_state["worker_results"]), 2)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Specialists Run", len(final_state["worker_results"]))
    m2.metric("Total Agent Work Time", f"{worker_sum}s", help="Sum of individual specialist durations")
    m3.metric("Wall-Clock Time", f"{wall_elapsed}s", help="End-to-end parallel execution time")
    m4.metric(
        "Maker-Checker Verdict",
        final_state["audit_status"],
        delta=f"Revisions: {final_state['revision_count']}",
    )

    # Final Resolution
    st.subheader("2. Final Customer Resolution & Operations Plan")
    if final_state["audit_status"] == "APPROVED":
        st.success(f"Compliance Audit PASSED: {final_state['audit_notes']}")
    else:
        st.warning(f"Compliance Audit Note ({final_state['audit_status']}): {final_state['audit_notes']}")

    st.markdown(final_state["draft_response"])

    # Specialist Breakdown
    st.subheader("3. Parallel Specialist Desk Trace")
    spec_cols = st.columns(max(len(final_state["worker_results"]), 1))
    for idx, w in enumerate(final_state["worker_results"]):
        with spec_cols[idx]:
            with st.container(border=True):
                st.markdown(f"**{w['label']}**")
                st.caption(f"Latency: `{w['elapsed_sec']}s` | Tools: `{', '.join(w['tools_used']) or 'None'}`")
                st.caption(f"*Task:* {w['instruction']}")
                st.markdown(w["output"])

