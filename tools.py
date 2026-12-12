"""
Scoped tools and simulated Global Banking Platform data for each specialist desk.
"""

from langchain_core.tools import tool

CUSTOMER_PROFILES = {
    "CUST-901 (Priya Nair — Premier Global)": {
        "customer_id": "CUST-901",
        "name": "Priya Nair",
        "tier": "Premier Global",
        "home_country": "India",
        "kyc_status": "Verified (Enhanced Tier 3)",
        "annual_limit_usd": 250000,
        "annual_used_usd": 42000,
        "wallets": {"USD": 38500.00, "EUR": 12400.00, "GBP": 6200.00, "INR": 845000.00, "SGD": 4100.00},
        "card_last4": "4821",
        "card_status": "Active (Temp Block on POS in UK — suspected travel mismatch)",
        "active_travel_notice": "None",
        "pending_wire": "SWF-2026-88412",
    },
    "CUST-402 (Liam Carter — Expat Plus)": {
        "customer_id": "CUST-402",
        "name": "Liam Carter",
        "tier": "Expat Plus",
        "home_country": "United Kingdom",
        "kyc_status": "Verified (Tier 2)",
        "annual_limit_usd": 100000,
        "annual_used_usd": 68000,
        "wallets": {"USD": 9200.00, "EUR": 5400.00, "GBP": 18300.00, "SGD": 1500.00},
        "card_last4": "9104",
        "card_status": "Active",
        "active_travel_notice": "Singapore (expires tomorrow)",
        "pending_wire": "SEPA-2026-33109",
    },
    "CUST-778 (Sofia Alvarez — Standard Global)": {
        "customer_id": "CUST-778",
        "name": "Sofia Alvarez",
        "tier": "Standard Global",
        "home_country": "United States",
        "kyc_status": "Pending Address Re-verification",
        "annual_limit_usd": 50000,
        "annual_used_usd": 47500,
        "wallets": {"USD": 6400.00, "EUR": 850.00},
        "card_last4": "3319",
        "card_status": "Active",
        "active_travel_notice": "None",
        "pending_wire": "None",
    },
}

_CUSTOMERS_BY_ID = {v["customer_id"]: v for v in CUSTOMER_PROFILES.values()}

_FX_RATES_TO_USD = {
    "USD": 1.0,
    "EUR": 1.085,
    "GBP": 1.275,
    "SGD": 0.745,
    "INR": 0.0119,
    "JPY": 0.0067,
    "AED": 0.2723,
}

_TIER_FX_SPREAD = {
    "Premier Global": 0.0015,   # 15 bps
    "Expat Plus": 0.0045,       # 45 bps
    "Standard Global": 0.0085,  # 85 bps
}


# ---------------------------------------------------------------------------
# 1. FX & Remittance Desk Tools
# ---------------------------------------------------------------------------
@tool
def get_fx_quote(from_currency: str, to_currency: str, amount: float, tier: str = "Standard Global") -> str:
    """Get a live-simulated FX conversion quote including tier-based spread and 24h rate-lock eligibility."""
    src = from_currency.upper().strip()
    dst = to_currency.upper().strip()
    if src not in _FX_RATES_TO_USD or dst not in _FX_RATES_TO_USD:
        return f"Unsupported currency pair {src}/{dst}. Supported: {', '.join(_FX_RATES_TO_USD.keys())}."
    mid_rate = _FX_RATES_TO_USD[src] / _FX_RATES_TO_USD[dst]
    spread = _TIER_FX_SPREAD.get(tier, 0.0085)
    effective_rate = mid_rate * (1.0 - spread)
    converted = amount * effective_rate
    lock_eligible = tier in ("Premier Global", "Expat Plus")
    return (
        f"FX Quote ({src} -> {dst}) for {tier}: "
        f"Mid-market={mid_rate:.4f}, Spread={spread*100:.2f}%, Effective={effective_rate:.4f}. "
        f"{amount:,.2f} {src} = {converted:,.2f} {dst}. "
        f"24h Rate-Lock Eligible: {'Yes (free)' if lock_eligible else 'No (upgrade to Expat Plus or Premier)'}."
    )


@tool
def check_wire_transfer_status(reference_id: str) -> str:
    """Look up the status of a cross-border SWIFT, SEPA, or Faster Payments wire transfer."""
    wires = {
        "SWF-2026-88412": (
            "Wire SWF-2026-88412 (USD 18,500 to London, UK): Held at intermediary bank for "
            "beneficiary purpose code verification (MT103 field 70). Estimated release: 4 business hours after verification."
        ),
        "SEPA-2026-33109": (
            "Wire SEPA-2026-33109 (EUR 4,200 to Berlin, DE): Cleared SEPA Instant rail. "
            "Credited to beneficiary account."
        ),
    }
    return wires.get(
        reference_id.strip().upper(),
        f"Wire {reference_id}: No active hold found; standard SWIFT gpi settlement takes 1-2 business days.",
    )


@tool
def calculate_corridor_fee(source_country: str, destination_country: str, amount_usd: float, tier: str = "Standard Global") -> str:
    """Calculate wire transfer fees, correspondent fees, and regional tax/levy rules for a remittance corridor."""
    base_fee = 0.0 if tier == "Premier Global" else (12.0 if tier == "Expat Plus" else 25.0)
    correspondent_fee = 0.0 if tier == "Premier Global" else 15.0
    notes = []
    if source_country.lower() in ("india", "in") and amount_usd > 8500:
        notes.append("India LRS note: Transfers above INR 7L (~USD 8,500) in a financial year may attract TCS depending on purpose (education/medical vs general).")
    if destination_country.lower() in ("uk", "united kingdom", "germany", "france", "eu"):
        notes.append("Local rail optimization: Eligible for FPS/SEPA routing if funded from GBP/EUR wallet (0 correspondent fee).")
    note_str = " ".join(notes) if notes else "Standard SWIFT gpi corridor."
    return (
        f"Corridor {source_country} -> {destination_country} (USD {amount_usd:,.2f}, {tier}): "
        f"Bank Wire Fee=${base_fee:.2f}, Correspondent Fee=${correspondent_fee:.2f}. {note_str}"
    )


# ---------------------------------------------------------------------------
# 2. Compliance & KYC Desk Tools
# ---------------------------------------------------------------------------
@tool
def check_kyc_and_limit(customer_id: str, amount_usd: float, destination_country: str) -> str:
    """Check customer KYC status, remaining annual cross-border limit, and EDD requirements."""
    cust = _CUSTOMERS_BY_ID.get(customer_id.strip().upper())
    if not cust:
        return f"Customer {customer_id} not found in Global KYC registry."
    remaining = cust["annual_limit_usd"] - cust["annual_used_usd"]
    within_limit = amount_usd <= remaining
    edd_needed = amount_usd > 25000 or "Pending" in cust["kyc_status"]
    return (
        f"KYC for {cust['customer_id']} ({cust['name']}): Status='{cust['kyc_status']}'. "
        f"Annual Limit=${cust['annual_limit_usd']:,}, Used=${cust['annual_used_usd']:,}, Remaining=${remaining:,}. "
        f"Requested=${amount_usd:,.2f} to {destination_country}: "
        f"Within Limit={'YES' if within_limit else 'NO (exceeds remaining annual cap)'}. "
        f"Enhanced Due Diligence / Hold Required: {'YES' if edd_needed else 'NO'}."
    )


@tool
def screen_corridor_sanctions(destination_country: str, purpose: str) -> str:
    """Screen a destination country and transfer purpose against AML/OFAC/sanctions rules."""
    restricted = {"north korea", "iran", "syria", "cuba", "russia"}
    elevated = {"turkey", "uae", "nigeria", "pakistan", "cayman islands"}
    dest = destination_country.lower().strip()
    if dest in restricted:
        return f"BLOCKED: {destination_country} is a sanctioned jurisdiction. Transfer cannot be processed."
    if dest in elevated:
        return (
            f"ELEVATED RISK: {destination_country} for '{purpose}' requires source-of-funds documentation "
            "and manual Level-2 Compliance Officer sign-off (SLA: 24 hours)."
        )
    return f"CLEARED: {destination_country} for '{purpose}' passed automated AML/sanctions screening."


# ---------------------------------------------------------------------------
# 3. Global Cards & Travel Desk Tools
# ---------------------------------------------------------------------------
@tool
def get_card_status_and_alerts(customer_id: str) -> str:
    """Check international card status, recent fraud/travel blocks, and active travel notices."""
    cust = _CUSTOMERS_BY_ID.get(customer_id.strip().upper())
    if not cust:
        return f"No card profile found for {customer_id}."
    return (
        f"Card ending {cust['card_last4']} for {cust['customer_id']}: "
        f"Status='{cust['card_status']}'. Active Travel Notice='{cust['active_travel_notice']}'."
    )


@tool
def set_travel_notice(customer_id: str, country: str, start_date: str, end_date: str) -> str:
    """Register a travel notice and enable multi-currency wallet auto-routing for a customer's card."""
    cust = _CUSTOMERS_BY_ID.get(customer_id.strip().upper())
    if not cust:
        return f"Cannot set travel notice: {customer_id} not found."
    return (
        f"Travel notice registered for {cust['customer_id']} (card *{cust['card_last4']}): "
        f"{country} from {start_date} to {end_date}. Multi-currency auto-routing enabled; POS travel block cleared."
    )


@tool
def check_dcc_fee_refund_eligibility(transaction_id: str, merchant_country: str, amount_usd: float, tier: str = "Standard Global") -> str:
    """Check if a Dynamic Currency Conversion (DCC) or foreign transaction fee is eligible for refund."""
    if tier == "Premier Global":
        return (
            f"Transaction {transaction_id} ({merchant_country}, ${amount_usd:,.2f}): "
            "Premier Global waives all foreign transaction fees. Eligible for instant goodwill credit of 3% DCC/FX fee."
        )
    return (
        f"Transaction {transaction_id} ({merchant_country}, ${amount_usd:,.2f}): "
        f"{tier} customers are not auto-eligible for DCC refunds unless merchant billed in home currency without consent (dispute SLA: 5 business days)."
    )


# ---------------------------------------------------------------------------
# 4. Multi-Currency Accounts Desk Tools
# ---------------------------------------------------------------------------
@tool
def get_wallet_balances(customer_id: str) -> str:
    """Return balances across all multi-currency wallets for a Global Banking customer."""
    cust = _CUSTOMERS_BY_ID.get(customer_id.strip().upper())
    if not cust:
        return f"No wallets found for {customer_id}."
    formatted = ", ".join(f"{ccy}: {bal:,.2f}" for ccy, bal in cust["wallets"].items())
    return f"Wallets for {cust['customer_id']} ({cust['tier']}): {formatted}."


@tool
def check_fee_waiver_eligibility(customer_id: str, fee_type: str) -> str:
    """Check whether a customer qualifies for fee waivers on international wires, ATM withdrawals, or FX markups."""
    cust = _CUSTOMERS_BY_ID.get(customer_id.strip().upper())
    if not cust:
        return f"Customer {customer_id} not found."
    tier = cust["tier"]
    if tier == "Premier Global":
        return f"{cust['customer_id']} (Premier Global): Eligible for 100% waiver on outgoing SWIFT fees, global ATM fees, and priority FX spread (15 bps)."
    if tier == "Expat Plus":
        return f"{cust['customer_id']} (Expat Plus): Eligible for 2 free international wires/month and free ATM withdrawals up to $1,500/month. Standard {fee_type} rules apply beyond quota."
    return f"{cust['customer_id']} (Standard Global): Not eligible for automated {fee_type} waivers."


FX_REMITTANCE_TOOLS = [get_fx_quote, check_wire_transfer_status, calculate_corridor_fee]
COMPLIANCE_KYC_TOOLS = [check_kyc_and_limit, screen_corridor_sanctions]
CARDS_TRAVEL_TOOLS = [get_card_status_and_alerts, set_travel_notice, check_dcc_fee_refund_eligibility]
MULTICURRENCY_TOOLS = [get_wallet_balances, check_fee_waiver_eligibility]

