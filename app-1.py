import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px


# ==========================================================
# 1. APPLICATION CONFIGURATION
# ==========================================================

st.set_page_config(
    page_title="ETFT X-Ray",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

APP_NAME = "ETFT X-Ray"

SNAPSHOT_DATE = "1 January 2027"

DATA_SOURCE = (
    "NDC Product Specification v1.2, "
    "revised 26 November 2026, and snapshot "
    "copied from the Alloco application."
)

# These values are inherited from the initial prototype.
# Verify them against the official product terms before
# presenting them as confirmed current fees.

ANNUAL_MANAGEMENT_FEE = 0.50

ASSUMED_REDEMPTION_FEE = 0.10

REDEMPTION_THRESHOLD_DAYS = 90


# ==========================================================
# 2. ETFT DATA
# ==========================================================

ETFT_DATA = {

    "NDC": {

        "name": "NVIDIA Corp. ETFT",

        "description": (
            "An investment product following "
            "NVIDIA's disclosed investments."
        ),

        "snapshot": SNAPSHOT_DATE,

        "holdings": [

            ("SPCX",
             "Space Exploration Technologies (Class A)",
             41.10),

            ("INTC",
             "Intel",
             35.33),

            ("CRWV",
             "CoreWeave (Class A)",
             8.85),

            ("USD",
             "Cash",
             5.25),

            ("COHR",
             "Coherent",
             4.58),

            ("SNPS",
             "Synopsys",
             3.36),

            ("NOK",
             "Nokia",
             1.49),

        ]
    }

}


# ==========================================================
# 3. DATA PROCESSING
# ==========================================================

@st.cache_data
def load_holdings(etft_symbol):

    product = ETFT_DATA[etft_symbol]

    df = pd.DataFrame(
        product["holdings"],
        columns=["ticker", "name", "weight"]
    )

    if df.empty:
        raise ValueError("No holdings available.")

    if df["weight"].isnull().any():
        raise ValueError("Missing portfolio weights.")

    if (df["weight"] < 0).any():
        raise ValueError("Negative portfolio weights detected.")

    if df["ticker"].duplicated().any():
        raise ValueError("Duplicate holdings detected.")

    total = df["weight"].sum()

    if total <= 0:
        raise ValueError("Invalid portfolio allocation.")

    # Normalize rounded weights for calculations.
    df["normalized_weight"] = (
        df["weight"] / total
    )

    return df


# ==========================================================
# 4. PORTFOLIO ANALYTICS ENGINE
# ==========================================================

def calculate_metrics(df):

    total_weight = df["weight"].sum()

    cash = df[
        df["ticker"] == "USD"
    ]["normalized_weight"].sum()

    stocks = df[
        df["ticker"] != "USD"
    ].copy()

    if stocks.empty:
        raise ValueError("No invested holdings found.")

    stock_weights = stocks["normalized_weight"]

    invested_weight = stock_weights.sum()

    # Normalize invested holdings separately.
    invested_weights = (
        stock_weights / invested_weight
    )

    # Top two concentration across the entire portfolio.
    top_two = stocks.nlargest(2, "weight")

    top_two_portfolio = (
        top_two["normalized_weight"].sum() * 100
    )

    # Concentration among invested assets.
    top_two_invested = (
        top_two["weight"].sum()
        / stocks["weight"].sum()
        * 100
    )

    # Herfindahl-Hirschman Index.
    hhi = float(
        (invested_weights ** 2).sum()
    )

    # Effective number of equally sized holdings.
    effective_holdings = 1 / hhi

    return {

        "total_weight": total_weight,

        "cash": cash * 100,

        "invested": invested_weight * 100,

        "stock_count": len(stocks),

        "top_two_names": ", ".join(
            top_two["ticker"].tolist()
        ),

        "top_two_portfolio": top_two_portfolio,

        "top_two_invested": top_two_invested,

        "hhi": hhi,

        "effective_holdings": effective_holdings,

    }


# ==========================================================
# 5. INVESTMENT ALLOCATION ENGINE
# ==========================================================

def calculate_allocation(df, investment):

    result = df.copy()

    result["allocation"] = (
        result["normalized_weight"] * investment
    )

    return result


# ==========================================================
# 6. PRICE MOVEMENT SIMULATOR
# ==========================================================

def simulate_portfolio(df, investment, price_changes):

    result = df.copy()

    result["price_change"] = (
        result["ticker"]
        .map(price_changes)
        .fillna(0)
    )

    result["initial_value"] = (
        result["normalized_weight"] * investment
    )

    result["new_value"] = (
        result["initial_value"]
        * (1 + result["price_change"] / 100)
    )

    original_value = result["initial_value"].sum()

    new_value = result["new_value"].sum()

    profit_loss = new_value - original_value

    percentage_change = (
        profit_loss / original_value * 100
        if original_value > 0
        else 0
    )

    return {

        "new_value": new_value,

        "profit_loss": profit_loss,

        "percentage_change": percentage_change,

        "details": result

    }


# ==========================================================
# 7. FEE CALCULATOR
# ==========================================================

def calculate_fees(investment, days):

    annual_fee = (
        investment
        * (ANNUAL_MANAGEMENT_FEE / 100)
    )

    management_fee = (
        annual_fee * days / 365
    )

    # Illustrative assumption from the initial prototype.
    # Confirm the redemption schedule from official terms.

    redemption_rate = (
        ASSUMED_REDEMPTION_FEE
        if days < REDEMPTION_THRESHOLD_DAYS
        else 0
    )

    redemption_fee = (
        investment * redemption_rate / 100
    )

    return {

        "annual_management": annual_fee,

        "management_fee": management_fee,

        "redemption_rate": redemption_rate,

        "redemption_fee": redemption_fee,

        "total_fees": (
            management_fee + redemption_fee
        )

    }


# ==========================================================
# 8. PORTFOLIO INTERPRETATION
# ==========================================================

def generate_portfolio_reading(metrics):

    top_names = metrics["top_two_names"]

    top_percentage = metrics["top_two_portfolio"]

    effective = metrics["effective_holdings"]

    cash = metrics["cash"]

    return f"""
    The two largest holdings, {top_names}, represent
    approximately {top_percentage:.2f}% of the entire
    portfolio.

    Although the portfolio contains {metrics['stock_count']}
    invested assets, its concentration corresponds to
    approximately {effective:.2f} equally sized positions
    among those invested assets.

    Cash represents approximately {cash:.2f}% of the
    portfolio.

    The largest positions therefore have a substantial
    influence on the portfolio's hypothetical performance.
    """


# ==========================================================
# 9. SIDEBAR
# ==========================================================

st.sidebar.title("🔍 ETFT X-Ray")

st.sidebar.caption(
    "Portfolio intelligence and analysis"
)

selected_etft = st.sidebar.selectbox(

    "Select an ETFT",

    options=list(ETFT_DATA.keys()),

    format_func=lambda x: ETFT_DATA[x]["name"]

)

st.sidebar.divider()

st.sidebar.markdown(
    "### Data information"
)

st.sidebar.caption(
    "Current dataset: Historical snapshot"
)

st.sidebar.caption(
    f"Snapshot date: {SNAPSHOT_DATE}"
)

st.sidebar.caption(
    "Live synchronization: Not available"
)


# ==========================================================
# 10. LOAD SELECTED PRODUCT
# ==========================================================

try:

    df = load_holdings(selected_etft)

    metrics = calculate_metrics(df)

except Exception as error:

    st.error(f"Data processing error: {error}")

    st.stop()


product = ETFT_DATA[selected_etft]


# ==========================================================
# 11. APPLICATION HEADER
# ==========================================================

st.title("🔍 ETFT X-Ray")

st.caption(
    "See beyond the token. Understand the portfolio."
)

st.info(
    f"""
    **{product['name']} ({selected_etft})**

    Data snapshot: {product['snapshot']}.

    This is a historical snapshot, not live portfolio data.

    Independent community tool. Not financial advice.
    """
)

if "NVDA" not in df["ticker"].values:

    st.warning(
        "This snapshot contains no NVIDIA (NVDA) stock. "
        "The product follows NVIDIA's disclosed investments "
        "in other companies. Product naming should not be "
        "confused with direct ownership of NVIDIA shares."
    )


# ==========================================================
# 12. PORTFOLIO OVERVIEW
# ==========================================================

st.header("Portfolio Overview")

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Invested assets",
    f"{metrics['invested']:.2f}%"
)

c2.metric(
    "Cash allocation",
    f"{metrics['cash']:.2f}%"
)

c3.metric(
    "Top two holdings",
    f"{metrics['top_two_portfolio']:.2f}%"
)

c4.metric(
    "Effective holdings",
    f"{metrics['effective_holdings']:.2f}"
)

st.caption(
    f"Original listed weights: "
    f"{metrics['total_weight']:.2f}%. "
    "Calculations normalize the rounded weights to 100%."
)


# ==========================================================
# 13. INVESTMENT ALLOCATION
# ==========================================================

st.divider()

st.header("Investment Allocation")

investment = st.number_input(

    "How much would you like to analyse? (USDC)",

    min_value=100.0,

    max_value=1000000.0,

    value=100.0,

    step=50.0

)

allocation = calculate_allocation(
    df,
    investment
)

fig = px.bar(

    allocation.sort_values(
        "allocation",
        ascending=True
    ),

    x="allocation",

    y="ticker",

    orientation="h",

    text="allocation",

    color="allocation",

    color_continuous_scale="Blues",

    hover_data=["name", "weight"]

)

fig.update_layout(

    title="Portfolio Allocation",

    xaxis_title="Allocation (USDC)",

    yaxis_title="Asset",

    showlegend=False,

)

st.plotly_chart(
    fig,
    use_container_width=True
)

display_allocation = allocation[
    ["ticker", "name", "weight", "allocation"]
].copy()

display_allocation.columns = [

    "Ticker",

    "Asset",

    "Original Weight (%)",

    "Allocation (USDC)"

]

st.dataframe(

    display_allocation.round(4),

    use_container_width=True,

    hide_index=True

)


# ==========================================================
# 14. PORTFOLIO CONCENTRATION
# ==========================================================

st.divider()

st.header("Portfolio Concentration Analysis")

st.write(
    "We examine how portfolio weights are distributed "
    "across invested assets."
)

col1, col2 = st.columns(2)

col1.metric(
    "HHI",
    f"{metrics['hhi']:.4f}"
)

col2.metric(
    "Effective holdings",
    f"{metrics['effective_holdings']:.2f}"
)

st.write(
    f"Top two holdings: {metrics['top_two_names']}"
)

st.write(
    f"Combined share of total portfolio: "
    f"{metrics['top_two_portfolio']:.2f}%"
)

st.write(
    f"Combined share of invested assets: "
    f"{metrics['top_two_invested']:.2f}%"
)

with st.expander("Understand the mathematics"):

    st.markdown(
        """
        **Herfindahl-Hirschman Index (HHI)**

        HHI is calculated by squaring each holding's
        normalized portfolio weight and adding the results.

        Formula:

        HHI = w1² + w2² + ... + wn²

        **Effective number of holdings**

        Effective holdings = 1 / HHI

        This estimates how many equally weighted holdings
        would produce the same concentration.

        It does not measure every dimension of investment risk.
        """
    )


# ==========================================================
# 15. INTERACTIVE PRICE STRESS TEST
# ==========================================================

st.divider()

st.header("Interactive Price Stress Test")

st.write(
    "Explore hypothetical price movements and observe "
    "how they affect the portfolio's calculated value."
)

price_changes = {}

stock_assets = df[
    df["ticker"] != "USD"
]

with st.expander(
    "Adjust individual asset price movements",
    expanded=True
):

    for _, row in stock_assets.iterrows():

        price_changes[row["ticker"]] = st.slider(

            f"{row['name']} ({row['ticker']})",

            min_value=-100,

            max_value=100,

            value=0,

            step=1,

            key=f"move_{row['ticker']}"

        )


simulation = simulate_portfolio(

    df,

    investment,

    price_changes

)

s1, s2, s3 = st.columns(3)

s1.metric(
    "Initial value",
    f"{investment:.2f} USDC"
)

s2.metric(
    "Simulated value",
    f"{simulation['new_value']:.2f} USDC"
)

s3.metric(
    "Profit / Loss",
    f"{simulation['profit_loss']:+.2f} USDC",
    f"{simulation['percentage_change']:+.2f}%"
)

st.caption(
    "Illustrative scenario only. Assumes cash remains unchanged "
    "and ignores fees, rebalancing, trading costs and timing."
)


# ==========================================================
# 16. FEE ESTIMATOR
# ==========================================================

st.divider()

st.header("Estimated Investment Costs")

holding_days = st.number_input(

    "How many days do you plan to hold?",

    min_value=0,

    max_value=3650,

    value=30,

    step=1

)

fees = calculate_fees(

    investment,

    holding_days

)

f1, f2, f3 = st.columns(3)

f1.metric(

    "Management fee",

    f"{fees['management_fee']:.4f} USDC"

)

f2.metric(

    "Redemption fee",

    f"{fees['redemption_fee']:.4f} USDC"

)

f3.metric(

    "Estimated total",

    f"{fees['total_fees']:.4f} USDC"

)

st.caption(

    f"Management fee assumption: "
    f"{ANNUAL_MANAGEMENT_FEE:.2f}% annually, "
    f"prorated over {holding_days} days."

)

st.warning(

    "The redemption fee calculation uses the initial "
    "prototype's assumed 0.10% fee below 90 days and "
    "0% thereafter. This schedule must be verified against "
    "the official product terms. Actual costs may differ. "
    "Gas and execution costs are excluded."

)


# ==========================================================
# 17. PLAIN-LANGUAGE PORTFOLIO READING
# ==========================================================

st.divider()

st.header("Portfolio Intelligence")

st.write(
    generate_portfolio_reading(metrics)
)


# ==========================================================
# 18. EXPORT ANALYSIS
# ==========================================================

st.divider()

st.header("Export Portfolio Analysis")

export_df = allocation[
    ["ticker", "name", "weight", "allocation"]
].copy()

csv = export_df.to_csv(
    index=False
).encode("utf-8")

st.download_button(

    label="Download Portfolio Analysis (CSV)",

    data=csv,

    file_name=f"{selected_etft}_portfolio_analysis.csv",

    mime="text/csv"

)


# ==========================================================
# 19. DISCLOSURES
# ==========================================================

st.divider()

st.header("Important Information")

st.markdown(

    """
    - Holdings are based on a historical snapshot.
    - This application does not currently synchronize
      with Alloco's live product data.
    - Portfolio calculations use normalized listed weights.
    - Historical simulations are not actual future returns.
    - Hypothetical price movements are not predictions.
    - Effective holdings measure concentration, not complete risk.
    - Investment cost estimates are illustrative.
    - This application is an independent community project.
    - It is not affiliated with or endorsed by NVIDIA.
    - This application does not execute investments.
    """

)

st.caption(
    f"Data reference: {DATA_SOURCE}"
)

st.caption(
    "ETFT X-Ray | Independent Portfolio Intelligence Tool"
)
