"""
ParhoPay - Abhi parho, paise baad mein do (Study now, pay later)
=============================================================
Educational prototype for Assignment 4 (Financial Innovation and Technology).

Fintech model: Buy Now Pay Later (BNPL).
ParhoPay lets university students buy laptops, phones, books and courses, or pay a
semester fee, and split the price into 3, 4 or 6 interest-free instalments.
The merchant or university pays ParhoPay a fee for each sale; the student pays
no interest. A student score built from alternative data (bill payments,
enrolment, CGPA, affordability) decides who is approved and for how much.

All data in this app is simulated. No real personal data is used.
"""

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Page setup and constants
# ---------------------------------------------------------------------------
st.set_page_config(page_title="ParhoPay | Study now, pay later", page_icon="🎓", layout="wide")

PLATFORM_NAME = "ParhoPay"
TAGLINE = "Abhi parho, paise baad mein do: study now, pay later in zero-interest instalments."
SCORE_MIN, SCORE_MAX = 300, 900
SAMPLE_DATA_PATH = "data/sample_customers.csv"
REQUIRED_COLUMNS = [
    "customer_id", "city", "item", "price", "instalments", "cgpa", "monthly_income",
    "bills_on_time_pct", "previous_plans_repaid", "enrolment_verified", "guardian_cosigner",
]
MERCHANT_FEE_BY_ITEM = {  # % of price paid by the shop or university to ParhoPay
    "Laptop": 7.0, "Smartphone": 7.0, "Tablet": 7.0, "Books and course": 8.0, "Semester fee": 4.0,
}

DISCLAIMER = (
    "⚠️ **Educational prototype only.** ParhoPay is a student project for a university "
    "assignment. It is not a real lender, no money moves here, and nothing in this app is "
    "financial advice. All names and figures are simulated."
)


def format_rs(amount: float) -> str:
    """Format a number as Pakistani rupees, e.g. Rs 30,000."""
    return f"Rs {amount:,.0f}"


# ---------------------------------------------------------------------------
# Core financial logic
# ---------------------------------------------------------------------------
def build_schedule(price: float, instalments: int, first_at_checkout: bool = True) -> pd.DataFrame:
    """
    Split a price into equal interest-free instalments.
    Instalment 1 is paid at checkout; the rest are due every 30 days.
    The last instalment absorbs any rounding so the total always equals the price.
    """
    base = round(price / instalments)
    amounts = [base] * (instalments - 1) + [price - base * (instalments - 1)]
    rows = []
    remaining = price
    for i, amount in enumerate(amounts, start=1):
        remaining -= amount
        due = "At checkout" if (i == 1 and first_at_checkout) else f"Day {30 * (i - 1)}"
        rows.append({"Instalment": i, "Due": due, "Amount (Rs)": amount,
                     "Still owed after (Rs)": remaining})
    return pd.DataFrame(rows)


def student_score(bills_on_time_pct: float, previous_plans_repaid: int, monthly_instalment: float,
                  monthly_income: float, cgpa: float, enrolment_verified: bool,
                  guardian_cosigner: bool) -> int:
    """
    Alternative credit score (300-900) for students with no credit history.

    Weights (share of the 600 points above the 300 floor):
      - Bill-payment record       35% : utility and mobile bills paid on time
      - ParhoPay track record      15% : earlier plans fully repaid (capped at 3)
      - Affordability             25% : instalment as a share of family monthly income
      - Student profile           15% : CGPA (2.0 to 4.0)
      - Verification              10% : university enrolment verified, guardian co-signer
    """
    if monthly_income <= 0:
        affordability = 0.0
    else:
        ratio = monthly_instalment / monthly_income
        affordability = float(np.clip((0.40 - ratio) / 0.30, 0, 1))  # 10% or less = full marks

    points = (
        0.35 * np.clip(bills_on_time_pct, 0, 100) / 100
        + 0.15 * min(previous_plans_repaid, 3) / 3
        + 0.25 * affordability
        + 0.15 * np.clip((cgpa - 2.0) / 2.0, 0, 1)
        + 0.10 * (0.6 * enrolment_verified + 0.4 * guardian_cosigner)
    ) * (SCORE_MAX - SCORE_MIN)
    return int(round(SCORE_MIN + points))


def decision(score: int) -> dict:
    """Approval rule and spending limit for each score band."""
    if score >= 700:
        return {"band": "A", "decision": "Approved", "limit": 250_000, "note": "Any item, up to 6 instalments"}
    if score >= 550:
        return {"band": "B", "decision": "Approved with conditions", "limit": 150_000,
                "note": "25% first payment or a guardian co-signer"}
    if score >= 450:
        return {"band": "C", "decision": "Small limit", "limit": 40_000, "note": "Books and courses only"}
    return {"band": "D", "decision": "Declined", "limit": 0, "note": "Build history with bills first"}


def default_probability(score: int) -> float:
    """Assumed chance a plan is not fully repaid; falls as the score rises."""
    return float(0.25 * np.exp(-(score - SCORE_MIN) / 150))


def revenue_per_order(price: float, merchant_fee_pct: float, service_fee: float) -> dict:
    """ParhoPay's income from one BNPL order. The student pays no interest."""
    return {"Merchant fee": price * merchant_fee_pct / 100, "Student service fee": service_fee}


def cost_per_order(price: float, instalments: int, cost_of_funds_pct: float, loss_rate_pct: float,
                   txn_cost: float, kyc_cost: float, cac: float) -> dict:
    """
    Main costs of one order.
    ParhoPay pays the merchant up front and waits for instalments 2..n, so it borrows
    the unpaid balance for one month per instalment (cost of funds).
    """
    schedule = build_schedule(price, instalments)
    month_end_balances = schedule["Still owed after (Rs)"].iloc[:-1].sum()  # balance funded each month
    financed = price - schedule["Amount (Rs)"].iloc[0]
    return {
        "Cost of funds": month_end_balances * cost_of_funds_pct / 100 / 12,
        "Expected credit loss": financed * loss_rate_pct / 100,
        "Payment processing": instalments * txn_cost,
        "KYC and credit check": kyc_cost,
        "Customer acquisition": cac,
    }


@st.cache_data
def load_sample_data(path: str) -> pd.DataFrame:
    """Load the simulated customer file that ships with the repository."""
    return pd.read_csv(path)


def score_customers(df: pd.DataFrame) -> pd.DataFrame:
    """Add score, decision and default probability to a customer table."""
    df = df.copy()
    df["monthly_instalment"] = (df["price"] / df["instalments"]).round(0)
    df["score"] = df.apply(
        lambda r: student_score(float(r.bills_on_time_pct), int(r.previous_plans_repaid),
                                float(r.monthly_instalment), float(r.monthly_income), float(r.cgpa),
                                bool(r.enrolment_verified), bool(r.guardian_cosigner)),
        axis=1,
    )
    df["decision"] = df["score"].apply(lambda s: decision(s)["decision"])
    df["limit"] = df["score"].apply(lambda s: decision(s)["limit"])
    df["within_limit"] = df["price"] <= df["limit"]
    df["default_probability"] = df["score"].apply(default_probability).round(3)
    return df


# ---------------------------------------------------------------------------
# Header and sidebar
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .pp-hero {background: linear-gradient(120deg, #7C3AED 0%, #DB2777 60%, #F59E0B 100%);
              border-radius: 20px; padding: 28px 32px; color: white; margin-bottom: 18px;}
    .pp-hero h1 {color: white; font-size: 2.6rem; margin: 0 0 4px 0; padding: 0;}
    .pp-hero p {color: #FDF4FF; font-size: 1.15rem; margin: 0 0 14px 0;}
    .pp-pill {display: inline-block; background: rgba(255,255,255,0.22); border: 1px solid rgba(255,255,255,0.45);
              border-radius: 999px; padding: 4px 14px; margin: 4px 6px 0 0; font-size: 0.9rem; font-weight: 600;}
    div[data-testid="stMetric"] {background: #F5F3FF; border: 1px solid #E9D5FF; border-radius: 16px;
              padding: 14px 18px;}
    div[data-testid="stMetricValue"] {color: #6D28D9;}
    .pp-card {background: #FFFFFF; border: 2px solid #E9D5FF; border-radius: 16px; padding: 14px;
              text-align: center; box-shadow: 0 2px 8px rgba(124,58,237,0.08);}
    .pp-card.today {background: #7C3AED; border-color: #7C3AED; color: white;}
    .pp-card .lbl {font-size: 0.85rem; opacity: 0.8;}
    .pp-card .amt {font-size: 1.35rem; font-weight: 700; margin-top: 2px;}
    button[data-baseweb="tab"] p {font-size: 1.02rem; font-weight: 600;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="pp-hero">
      <h1>🎓 {PLATFORM_NAME}</h1>
      <p><b>Abhi parho, paise baad mein do.</b> Laptop, phone, books or semester fee: split it into easy
      zero-interest instalments.</p>
      <span class="pp-pill">✅ 0% interest</span>
      <span class="pp-pill">📅 3, 4 or 6 instalments</span>
      <span class="pp-pill">⚡ Approval in 2 minutes</span>
      <span class="pp-pill">🏫 University fees too</span>
    </div>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    "Partner shops and universities pay ParhoPay a small fee, so **students pay no interest**. "
    "A **Student Score** built from bill payments, enrolment, CGPA and affordability decides who is approved."
)
st.info(DISCLAIMER)

with st.sidebar:
    st.header(PLATFORM_NAME)
    st.caption("Fintech model: Buy Now Pay Later (BNPL)")
    st.markdown(
        "**How to use this prototype**\n"
        "1. *Checkout*: split any price into instalments.\n"
        "2. *Student Score*: see who gets approved and why.\n"
        "3. *Revenue Model*: how ParhoPay earns money and what it costs.\n"
        "4. *Portfolio*: 300 simulated students scored at once.\n"
        "5. *All 12 Models*: where each course model fits."
    )
    st.divider()
    st.caption("Educational prototype. Not financial advice. Simulated data only.")

tab_checkout, tab_score, tab_rev, tab_port, tab_models = st.tabs(
    ["🛒 Checkout", "⭐ Student Score", "💰 Revenue Model", "📊 Portfolio", "🧩 All 12 Models"]
)

# ---------------------------------------------------------------------------
# Tab 1: Checkout / instalment calculator
# ---------------------------------------------------------------------------
with tab_checkout:
    st.header("🛒 Split any price")
    st.caption("Pick what you need, choose how many parts, and see your plan instantly.")
    c1, c2, c3 = st.columns(3)
    with c1:
        item = st.selectbox("What are you buying?", list(MERCHANT_FEE_BY_ITEM.keys()))
    with c2:
        price = st.number_input("Price (Rs)", min_value=5_000, max_value=500_000, value=120_000, step=1_000)
    with c3:
        n_inst = st.radio("Number of instalments", [3, 4, 6], index=1, horizontal=True)

    schedule = build_schedule(int(price), int(n_inst))
    m1, m2, m3 = st.columns(3)
    m1.metric("Pay today", format_rs(schedule["Amount (Rs)"].iloc[0]))
    m2.metric("Then each month", format_rs(schedule["Amount (Rs)"].iloc[1]))
    m3.metric("Total you pay", format_rs(schedule["Amount (Rs)"].sum()), "0% interest", delta_color="off")

    cols = st.columns(len(schedule))
    for col, (_, row) in zip(cols, schedule.iterrows()):
        css = "pp-card today" if row["Due"] == "At checkout" else "pp-card"
        col.markdown(f'<div class="{css}"><div class="lbl">{row["Due"]}</div>'
                     f'<div class="amt">{format_rs(row["Amount (Rs)"])}</div></div>', unsafe_allow_html=True)
    st.write("")

    st.subheader("Table 1: Your payment plan")
    st.dataframe(schedule.style.format({"Amount (Rs)": "{:,.0f}", "Still owed after (Rs)": "{:,.0f}"}),
                 hide_index=True, width="stretch")

    chart = alt.Chart(schedule).mark_bar(color="#7C3AED", cornerRadiusTopLeft=6, cornerRadiusTopRight=6).encode(
        x=alt.X("Instalment:O"),
        y=alt.Y("Still owed after (Rs):Q"),
        tooltip=["Instalment", "Due", "Amount (Rs)", "Still owed after (Rs)"],
    ).properties(title="Figure 1: Amount still owed after each instalment", height=280)
    st.altair_chart(chart, width="stretch")
    st.caption(f"Late payment: no interest. A flat Rs 300 late charge is given to charity, not kept by "
               f"{PLATFORM_NAME}. The shop pays a {MERCHANT_FEE_BY_ITEM[item]:.0f}% fee on this item.")

# ---------------------------------------------------------------------------
# Tab 2: Student score
# ---------------------------------------------------------------------------
with tab_score:
    st.header("Student Score (alternative credit scoring)")
    st.write("Most students have no bank loan history, so ParhoPay scores them on everyday data.")

    c1, c2 = st.columns(2)
    with c1:
        bills = st.slider("Utility and mobile bills paid on time (%)", 0, 100, 90)
        prev_plans = st.number_input("Earlier ParhoPay plans fully repaid", 0, 20, 1)
        income = st.number_input("Family monthly income (Rs)", min_value=0, max_value=2_000_000,
                                 value=80_000, step=5_000)
        if income == 0:
            st.warning("With no income entered, affordability scores zero.")
    with c2:
        cgpa = st.slider("CGPA", 2.0, 4.0, 3.2, 0.05)
        enrolled = st.checkbox("University enrolment verified", value=True)
        cosigner = st.checkbox("Guardian co-signer", value=False)
        sc_price = st.number_input("Price of the item (Rs)", 5_000, 500_000, 120_000, 1_000, key="sc_price")
        sc_inst = st.radio("Instalments", [3, 4, 6], index=1, horizontal=True, key="sc_inst")

    monthly_inst = sc_price / sc_inst
    score = student_score(bills, prev_plans, monthly_inst, income, cgpa, enrolled, cosigner)
    result = decision(score)

    s1, s2, s3 = st.columns(3)
    s1.metric("Student Score", f"{score} / {SCORE_MAX}")
    s2.metric("Decision", result["decision"])
    s3.metric("Spending limit", format_rs(result["limit"]))
    st.progress((score - SCORE_MIN) / (SCORE_MAX - SCORE_MIN))
    st.write(f"**Band {result['band']}:** {result['note']}. "
             f"Estimated chance of not repaying: {default_probability(score) * 100:.1f}%.")
    if result["limit"] and sc_price > result["limit"]:
        st.warning(f"This item ({format_rs(sc_price)}) is above the limit. Choose a cheaper item or add a co-signer.")

    ratio = monthly_inst / income if income else 1
    afford = float(np.clip((0.40 - ratio) / 0.30, 0, 1))
    breakdown = pd.DataFrame({
        "Factor": ["Bill-payment record (35%)", "ParhoPay track record (15%)", "Affordability (25%)",
                   "Student profile (15%)", "Verification (10%)"],
        "Points": [0.35 * bills / 100 * 600, 0.15 * min(prev_plans, 3) / 3 * 600, 0.25 * afford * 600,
                   0.15 * (cgpa - 2) / 2 * 600, 0.10 * (0.6 * enrolled + 0.4 * cosigner) * 600],
    })
    st.subheader("Table 2: Where the points come from")
    st.dataframe(breakdown.style.format({"Points": "{:.0f}"}), hide_index=True, width="stretch")
    st.caption(f"Instalment is {ratio * 100:.0f}% of family income. Score = 300 base + factor points.")

# ---------------------------------------------------------------------------
# Tab 3: Revenue model
# ---------------------------------------------------------------------------
with tab_rev:
    st.header("Revenue Model Simulator")
    st.write("Defaults match the worked example in the Assignment 3 report: a Rs 120,000 laptop in 4 instalments.")

    r1, r2, r3 = st.columns(3)
    with r1:
        rv_price = st.number_input("Order value (Rs)", 5_000, 500_000, 120_000, 1_000, key="rv_price")
        rv_inst = st.radio("Instalments", [3, 4, 6], index=1, horizontal=True, key="rv_inst")
    with r2:
        rv_mfee = st.slider("Merchant fee (% of price)", 0.0, 12.0, 7.0, 0.5)
        rv_sfee = st.number_input("Student service fee per plan (Rs)", 0, 5_000, 500, 50)
    with r3:
        rv_cof = st.slider("Cost of funds (% a year)", 0.0, 30.0, 15.0, 0.5)
        rv_loss = st.slider("Expected credit loss (% of amount financed)", 0.0, 15.0, 2.0, 0.5)

    k1, k2, k3 = st.columns(3)
    txn_cost = k1.number_input("Processing cost per instalment (Rs)", 0.0, 200.0, 20.0, 5.0)
    kyc_cost = k2.number_input("KYC and credit check per order (Rs)", 0.0, 1_000.0, 100.0, 10.0)
    cac = k3.number_input("Customer acquisition per order (Rs)", 0.0, 5_000.0, 500.0, 50.0)
    orders = st.slider("Orders per year (scale)", 1_000, 200_000, 50_000, 1_000)

    revenue = revenue_per_order(rv_price, rv_mfee, rv_sfee)
    costs = cost_per_order(rv_price, int(rv_inst), rv_cof, rv_loss, txn_cost, kyc_cost, cac)
    total_rev, total_cost = sum(revenue.values()), sum(costs.values())
    margin = total_rev - total_cost

    a1, a2, a3 = st.columns(3)
    a1.metric("Revenue per order", format_rs(total_rev))
    a2.metric("Cost per order", format_rs(total_cost))
    a3.metric("Profit per order", format_rs(margin),
              f"{(margin / total_rev * 100) if total_rev else 0:.1f}% of revenue")
    if margin < 0:
        st.warning("This order loses money. Raise the merchant fee or reduce credit losses.")

    table = pd.DataFrame(
        [("Revenue", k, v) for k, v in revenue.items()] + [("Cost", k, v) for k, v in costs.items()],
        columns=["Type", "Item", "Amount (Rs)"],
    )
    st.subheader("Table 3: Revenue and cost per order")
    st.dataframe(table.style.format({"Amount (Rs)": "{:,.0f}"}), hide_index=True, width="stretch")

    rev_chart = alt.Chart(table).mark_bar().encode(
        x=alt.X("Amount (Rs):Q"),
        y=alt.Y("Item:N", sort="-x", title=None),
        color=alt.Color("Type:N", scale=alt.Scale(domain=["Revenue", "Cost"], range=["#7C3AED", "#F43F5E"])),
        tooltip=["Type", "Item", alt.Tooltip("Amount (Rs):Q", format=",.0f")],
    ).properties(title="Figure 2: Where the money comes from and goes (one order)", height=300)
    st.altair_chart(rev_chart, width="stretch")

    st.subheader(f"Annual view at {orders:,} orders")
    y1, y2, y3 = st.columns(3)
    y1.metric("Annual revenue", format_rs(total_rev * orders))
    y2.metric("Annual variable cost", format_rs(total_cost * orders))
    y3.metric("Annual contribution", format_rs(margin * orders))
    st.caption("Fixed costs (salaries, office, licence, audit) are not included in the contribution figure.")

# ---------------------------------------------------------------------------
# Tab 4: Portfolio of simulated customers
# ---------------------------------------------------------------------------
with tab_port:
    st.header("Portfolio: 300 simulated students")
    st.write("Loaded from `data/sample_customers.csv`. You can upload a CSV with the same columns.")

    uploaded = st.file_uploader("Upload a customer CSV (optional)", type="csv")
    data = None
    if uploaded is not None:
        try:
            data = pd.read_csv(uploaded)
            missing_cols = [c for c in REQUIRED_COLUMNS if c not in data.columns]
            if missing_cols:
                st.error(f"Missing columns: {', '.join(missing_cols)}. Showing sample data instead.")
                data = None
            elif data.empty:
                st.error("Your file has no rows. Showing sample data instead.")
                data = None
        except Exception as err:  # bad file format
            st.error(f"Could not read that file ({err}). Showing sample data instead.")
            data = None
    if data is None:
        try:
            data = load_sample_data(SAMPLE_DATA_PATH)
        except FileNotFoundError:
            st.error("Sample data not found. Make sure data/sample_customers.csv is in the repository.")
            st.stop()

    scored = score_customers(data)
    approved = scored[(scored["limit"] > 0) & scored["within_limit"]]
    expected_loss = (approved["default_probability"] * (approved["price"] - approved["monthly_instalment"])).sum()

    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Applicants", len(scored))
    p2.metric("Approved", f"{len(approved)} ({len(approved) / len(scored) * 100:.0f}%)")
    p3.metric("Value approved", format_rs(approved["price"].sum()))
    p4.metric("Expected loss", format_rs(expected_loss))

    order = ["Approved", "Approved with conditions", "Small limit", "Declined"]
    counts = scored["decision"].value_counts().reindex(order, fill_value=0).reset_index()
    counts.columns = ["Decision", "Students"]
    dchart = alt.Chart(counts).mark_bar().encode(
        x=alt.X("Decision:N", sort=order), y="Students:Q",
        color=alt.Color("Decision:N", sort=order, legend=None,
                        scale=alt.Scale(range=["#7C3AED", "#A78BFA", "#F59E0B", "#F43F5E"])),
        tooltip=["Decision", "Students"],
    ).properties(title="Figure 3: Decisions across the portfolio", height=280)
    st.altair_chart(dchart, width="stretch")

    item_filter = st.multiselect("Filter by item", sorted(scored["item"].unique()))
    view = scored[scored["item"].isin(item_filter)] if item_filter else scored
    st.subheader("Table 4: Scored customers")
    st.dataframe(view.sort_values("score", ascending=False), hide_index=True, width="stretch")
    st.download_button("Download scored data (CSV)", view.to_csv(index=False), "parhopay_scored.csv", "text/csv")

# ---------------------------------------------------------------------------
# Tab 5: How all 12 course models appear
# ---------------------------------------------------------------------------
with tab_models:
    st.header("Where all 12 fintech models fit")
    st.write("ParhoPay is built on **one primary model: BNPL**. The other 11 models support it as features.")
    models = pd.DataFrame([
        ("Buy Now Pay Later (BNPL)", "Primary", "Split a laptop, phone, book or fee into 3, 4 or 6 interest-free instalments"),
        ("Alternative credit scoring", "Core feature", "Student Score from bills, enrolment, CGPA and affordability (Student Score tab)"),
        ("Digital payments and wallets", "Core feature", "Instalments paid by Raast, JazzCash, Easypaisa or card auto-debit"),
        ("Embedded finance", "Core feature", "'Pay with ParhoPay' button inside partner shops' checkout and the university fee portal"),
        ("RegTech", "Core feature", "Automatic NADRA KYC, AML screening and SECP digital-lending disclosures"),
        ("Open banking and APIs", "Supporting", "With consent, wallet and bank statements are read by API to check affordability"),
        ("InsurTech", "Supporting", "Optional device takaful on laptops and phones; plan written off on death or disability"),
        ("Digital (neo) banking", "Supporting", "Funding and collections through a partner digital bank account; ParhoPay is not a bank"),
        ("P2P lending", "Supporting", "Later phase: investors fund student plans through a licensed P2P partner"),
        ("Robo-advisory and wealth tech", "Supporting", "'Save for your next laptop' goal that invests small sums automatically"),
        ("Crowdfunding", "Supporting", "Alumni can sponsor a needy student's semester-fee plan"),
        ("Blockchain, crypto and DeFi", "Not used", "Crypto payments are not allowed in Pakistan without SBP approval; a normal database is used"),
    ], columns=["Fintech model", "Role in ParhoPay", "How it is used"])
    st.subheader("Table 5: The 12 course models in ParhoPay")
    st.dataframe(models, hide_index=True, width="stretch")

st.divider()
st.caption(f"{PLATFORM_NAME} prototype · Built with Python and Streamlit · {DISCLAIMER.replace('**', '')}")
