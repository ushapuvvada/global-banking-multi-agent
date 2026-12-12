"""
Multi-Agent LangGraph workflow for the Global Banking Platform.

Patterns combined:
1. Orchestrator-Worker (parallel fan-out via LangGraph Send)
2. Specialized Tool-Using Agents (4 scoped Global Banking desks)
3. Maker-Checker / Reflection Loop (Synthesizer <-> Compliance & Quality Checker)
"""

import operator
import time
from typing import Annotated, List, Literal

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from models import get_model, with_structured_output_safe
from tools import (
    CARDS_TRAVEL_TOOLS,
    COMPLIANCE_KYC_TOOLS,
    FX_REMITTANCE_TOOLS,
    MULTICURRENCY_TOOLS,
)

DeskName = Literal[
    "fx_remittance",
    "compliance_kyc",
    "cards_travel",
    "multicurrency_accounts",
]

DESK_META = {
    "fx_remittance": {
        "label": "FX & Remittance Desk",
        "tools": FX_REMITTANCE_TOOLS,
        "system_prompt": (
            "You are the FX & Remittance Specialist on a Global Banking platform. "
            "Always call your tools for every relevant part of the request: call get_fx_quote for any currency conversion, "
            "check_wire_transfer_status for any wire/SWIFT reference, and calculate_corridor_fee for cross-border transfer fees. "
            "Never invent rates or fees. Summarize findings concisely with exact numbers from tool outputs."
        ),
    },
    "compliance_kyc": {
        "label": "Compliance & KYC Desk",
        "tools": COMPLIANCE_KYC_TOOLS,
        "system_prompt": (
            "You are the Cross-Border Compliance & KYC Specialist. "
            "Always call your tools to verify KYC status, annual limits, and sanctions/AML screening. "
            "State clearly whether the action is CLEARED, ELEVATED RISK, or BLOCKED, and list any required holds/docs."
        ),
    },
    "cards_travel": {
        "label": "Global Cards & Travel Desk",
        "tools": CARDS_TRAVEL_TOOLS,
        "system_prompt": (
            "You are the Global Cards & Travel Specialist. "
            "Use your tools to inspect card status, register travel notices if requested (use today's date 2026-12-12 to 2026-12-26 if dates are not specified), "
            "and check DCC fee refunds. Report exact card digits, statuses, and refund eligibility."
        ),
    },
    "multicurrency_accounts": {
        "label": "Multi-Currency Accounts Desk",
        "tools": MULTICURRENCY_TOOLS,
        "system_prompt": (
            "You are the Multi-Currency Accounts Specialist. "
            "Always call your tools to check wallet balances and tier-based fee waiver eligibility. "
            "Recommend funding from local currency wallets when beneficial."
        ),
    },
}


class SpecialistTask(BaseModel):
    desk: DeskName = Field(description="Specialist desk to invoke.")
    instruction: str = Field(description="Specific sub-task for this specialist desk.")


class DispatchPlan(BaseModel):
    rationale: str = Field(description="Brief explanation of why these desks were selected.")
    tasks: List[SpecialistTask] = Field(
        description="1 to 4 specialist tasks to execute in parallel."
    )


class AuditVerdict(BaseModel):
    status: Literal["APPROVED", "REVISE"] = Field(
        description="APPROVED if accurate and compliant; REVISE if numbers, compliance blocks, or customer questions were missed."
    )
    notes: str = Field(
        description="Concise audit notes explaining what passed or what must be fixed."
    )


class BankingState(TypedDict):
    request: str
    customer_context: str
    orchestrator_rationale: str
    tasks: List[dict]
    worker_results: Annotated[List[dict], operator.add]
    draft_response: str
    audit_status: str
    audit_notes: str
    revision_count: int


class WorkerInput(TypedDict):
    desk: str
    instruction: str
    customer_context: str
    request: str


def _extract_tool_names(messages) -> List[str]:
    names = []
    for msg in messages:
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls:
            for tc in tool_calls:
                name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
                if name and name not in names:
                    names.append(name)
    return names


def build_banking_graph():
    """Compile and return the Global Banking multi-agent LangGraph."""
    model = get_model(temperature=0.0, max_tokens=900)
    orchestrator_llm = with_structured_output_safe(model, DispatchPlan)
    checker_llm = with_structured_output_safe(model, AuditVerdict)

    # Pre-build the 4 specialized tool-using agents
    specialist_agents = {
        desk: create_agent(
            model=model,
            tools=meta["tools"],
            system_prompt=meta["system_prompt"],
        )
        for desk, meta in DESK_META.items()
    }

    def orchestrator(state: BankingState):
        prompt = (
            "You are the Global Banking Platform Orchestrator.\n"
            "Analyze the customer's request and customer profile, then dispatch ONLY the relevant specialist desks "
            "to work in parallel.\n"
            "Available desks:\n"
            "- fx_remittance: FX conversion quotes, SWIFT/SEPA wire tracking, corridor fees/taxes\n"
            "- compliance_kyc: KYC verification status, annual cross-border limits, AML/sanctions screening\n"
            "- cards_travel: International card blocks, travel notices, DCC/foreign fee refunds\n"
            "- multicurrency_accounts: Multi-currency wallet balances, tier fee waiver eligibility\n\n"
            f"Customer Profile:\n{state['customer_context']}\n\n"
            f"Customer Request:\n{state['request']}"
        )
        plan: DispatchPlan = orchestrator_llm.invoke(prompt)
        # Deduplicate desks in case the model emits duplicates
        seen = set()
        unique_tasks = []
        for t in plan.tasks:
            if t.desk not in seen:
                seen.add(t.desk)
                unique_tasks.append({"desk": t.desk, "instruction": t.instruction})
        if not unique_tasks:
            unique_tasks = [{"desk": "multicurrency_accounts", "instruction": state["request"]}]
        return {
            "orchestrator_rationale": plan.rationale,
            "tasks": unique_tasks,
            "revision_count": 0,
        }

    def fan_out_specialists(state: BankingState):
        return [
            Send(
                "specialist_worker",
                {
                    "desk": t["desk"],
                    "instruction": t["instruction"],
                    "customer_context": state["customer_context"],
                    "request": state["request"],
                },
            )
            for t in state["tasks"]
        ]

    def specialist_worker(state: WorkerInput):
        desk = state["desk"]
        meta = DESK_META[desk]
        agent = specialist_agents[desk]
        t0 = time.perf_counter()
        prompt = (
            f"Customer Profile:\n{state['customer_context']}\n\n"
            f"Full Customer Request:\n{state['request']}\n\n"
            f"Your Assigned Task:\n{state['instruction']}"
        )
        result = agent.invoke({"messages": [HumanMessage(content=prompt)]})
        elapsed = round(time.perf_counter() - t0, 2)
        answer = result["messages"][-1].content.strip()
        tools_used = _extract_tool_names(result["messages"])
        return {
            "worker_results": [
                {
                    "desk": desk,
                    "label": meta["label"],
                    "instruction": state["instruction"],
                    "tools_used": tools_used,
                    "elapsed_sec": elapsed,
                    "output": answer,
                }
            ]
        }

    def synthesizer(state: BankingState):
        findings_block = "\n\n".join(
            f"### {w['label']} ({w['desk']})\n"
            f"Tools called: {', '.join(w['tools_used']) or 'None'}\n"
            f"Findings:\n{w['output']}"
            for w in state["worker_results"]
        )
        revision_note = ""
        if state.get("audit_status") == "REVISE" and state.get("audit_notes"):
            revision_note = (
                f"\n\nPREVIOUS DRAFT WAS FLAGGED BY COMPLIANCE CHECKER:\n"
                f"{state['audit_notes']}\n"
                "Fix every issue noted above."
            )

        messages = [
            SystemMessage(
                content=(
                    "You are the Senior Global Banking Resolution Lead (Maker). "
                    "Synthesize the specialist desk findings into a clear, accurate, executive-grade response "
                    "with two concise sections:\n"
                    "1. **Customer Resolution** (empathetic, actionable, exact figures & timelines)\n"
                    "2. **Internal Operations & Compliance Summary** (bulleted next steps, holds, or waivers applied)\n"
                    "Strict rule: Never promise execution if Compliance & KYC flagged BLOCKED, ELEVATED RISK, "
                    "Pending KYC, or limit exceeded."
                )
            ),
            HumanMessage(
                content=(
                    f"Customer Profile:\n{state['customer_context']}\n\n"
                    f"Customer Request:\n{state['request']}\n\n"
                    f"Specialist Findings:\n{findings_block}"
                    f"{revision_note}"
                )
            ),
        ]
        response = model.invoke(messages)
        return {
            "draft_response": response.content.strip(),
            "revision_count": state.get("revision_count", 0) + (
                1 if state.get("audit_status") == "REVISE" else 0
            ),
        }

    def compliance_checker(state: BankingState):
        findings_block = "\n\n".join(
            f"[{w['label']}] {w['output']}" for w in state["worker_results"]
        )
        prompt = (
            "You are the Global Banking Compliance & Quality Checker (Maker-Checker).\n"
            "Audit the Draft Response against the Specialist Findings and Customer Request.\n"
            "Check:\n"
            "1. Compliance safety: If any specialist reported BLOCKED, ELEVATED RISK, Pending KYC, or limit exceeded, "
            "does the draft clearly respect that hold/block instead of promising immediate execution?\n"
            "2. Numerical accuracy: Do FX rates, fees, balances, and limits match the specialist outputs?\n"
            "3. Completeness: Are all parts of the customer request addressed?\n\n"
            f"Customer Request:\n{state['request']}\n\n"
            f"Specialist Findings:\n{findings_block}\n\n"
            f"Draft Response:\n{state['draft_response']}"
        )
        verdict: AuditVerdict = checker_llm.invoke(prompt)
        return {
            "audit_status": verdict.status,
            "audit_notes": verdict.notes,
        }

    def route_after_checker(state: BankingState):
        if state["audit_status"] == "REVISE" and state.get("revision_count", 0) < 1:
            return "synthesizer"
        return END

    builder = StateGraph(BankingState)
    builder.add_node("orchestrator", orchestrator)
    builder.add_node("specialist_worker", specialist_worker)
    builder.add_node("synthesizer", synthesizer)
    builder.add_node("compliance_checker", compliance_checker)

    builder.add_edge(START, "orchestrator")
    builder.add_conditional_edges("orchestrator", fan_out_specialists, ["specialist_worker"])
    builder.add_edge("specialist_worker", "synthesizer")
    builder.add_edge("synthesizer", "compliance_checker")
    builder.add_conditional_edges(
        "compliance_checker",
        route_after_checker,
        {"synthesizer": "synthesizer", END: END},
    )

    return builder.compile()

