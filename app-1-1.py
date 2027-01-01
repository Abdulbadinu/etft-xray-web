import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import requests
from datetime import datetime, timezone

# ==========================================================
# 1. APP CONFIGURATION
# ==========================================================
st.set_page_config(
    page_title="ETFT X-Ray",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_NAME = "ETFT X-Ray"
SNAPSHOT_DATE = "1 January 2027"
DATA_SOURCE = (
    "NDC Product Specification v1.2, revised 26 November 2026, "
    "and holdings snapshot copied from the Alloco application."
)

# These are prototype assumptions, NOT verified NDC fees.
ANNUAL_MANAGEMENT_FEE = 0.50
ASSUMED_REDEMPTION_FEE = 0.10
REDEMPTION_THRESHOLD_DAYS = 90

ALPACA_DATA_URL = "https://data.alpaca.markets/v2/stocks"
ALPACA_SYMBOLS = ["INTC", "CRWV", "COHR", "SNPS", "NOK"]

ETFT_DATA = {
    "NDC": {
        "name": "NVIDIA Corp. ETFT",
        "description": "An investment product following NVIDIA's disclosed investments.",
        "snapshot": SNAPSHOT_DATE,
        "holdings": [
            ("SPCX", "Space Exploration Technologies (Class A)", 41.10),
            ("INTC", "Intel", 35.33),
            ("CRWV", "CoreWeave (Class A)", 8.85),
            ("USD", "Cash", 5.25),
            ("COHR", "Coherent", 4.58),
            ("SNPS", "Synopsys", 3.36),
            ("NOK", "Nokia", 1.49),
        ],
    }
}


# ==========================================================
# 2. PORTFOLIO DATA AND ANALYTICS
# ==========================================================
@st.cache_data
def load_holdings(etft_symbol):
    product = ETFT_DATA[etft_symbol]
    df = pd.DataFrame(
        product["holdings"],
        columns=["ticker", "name", "weight"],
    )

    if df.empty or df["weight"].isnull().any():
        raise ValueError("Holdings data is empty or contains missing weights.")
    if (df["weight"] < 0).any():
        raise ValueError("Negative portfolio weights detected.")
    if df["ticker"].duplicated().any():
        raise ValueError("Duplicate holdings detected.")

    total = df["weight"].sum()
    if total <= 0:
        raise ValueError("Invalid portfolio allocation.")

    df["normalized_weight"] = df["weight"] / total
    return df


def calculate_metrics(df):
    cash = df.loc[df["ticker"] == "USD", "normalized_weight"].sum()
    stocks = df[df["ticker"] != "USD"].copy()
    if stocks.empty:
        raise ValueError("No invested holdings found.")

    invested_weights = stocks["normalized_weight"] / stocks["normalized_weight"].sum()
    top_two = stocks.nlargest(2, "weight")
    hhi = float((invested_weights ** 2).sum())

    return {
        "total_weight": float(df["weight"].sum()),
        "cash": cash * 100,
        "invested": (1 - cash) * 100,
        "stock_count": len(stocks),
        "top_two_names": ", ".join(top_two["ticker"].tolist()),
        "top_two_portfolio": top_two["normalized_weight"].sum() * 100,
        "top_two_invested": top_two["weight"].sum() / stocks["weight"].sum() * 100,
        "hhi": hhi,
        "effective_holdings": 1 / hhi,
    }


def calculate_allocation(df, investment):
    result = df.copy()
    result["allocation"] = result["normalized_weight"] * investment
    return result


def simulate_portfolio(df, investment, price_changes):
    result = df.copy()
    result["price_change"] = result["ticker"].map(price_changes).fillna(0)
    result["initial_value"] = result["normalized_weight"] * investment
    result["new_value"] = result["initial_value"] * (1 + result["price_change"] / 100)
    original_value = result["initial_value"].sum()
    new_value = result["new_value"].sum()
    pnl = new_value - original_value
    return {
        "new_value": new_value,
        "profit_loss": pnl,
        "percentage_change": (pnl / original_value * 100) if original_value else 0,
        "details": result,
    }


def calculate_fees(investment, days):
    annual_fee = investment * (ANNUAL_MANAGEMENT_FEE / 100)
    management_fee = annual_fee * days / 365
    redemption_rate = ASSUMED_REDEMPTION_FEE if days < REDEMPTION_THRESHOLD_DAYS else 0
    redemption_fee = investment * redemption_rate / 100
    return {
        "annual_management": annual_fee,
        "management_fee": management_fee,
        "redemption_rate": redemption_rate,
        "redemption_fee": redemption_fee,
        "total_fees": management_fee + redemption_fee,
    }


def generate_portfolio_reading(metrics):
    return (
        f"The two largest holdings, {metrics['top_two_names']}, represent "
        f"approximately {metrics['top_two_portfolio']:.2f}% of the entire portfolio. "
        f"The portfolio contains {metrics['stock_count']} invested assets, with a "
        f"concentration equivalent to about {metrics['effective_holdings']:.2f} "
        f"equally sized invested positions. Cash represents approximately "
        f"{metrics['cash']:.2f}% of the portfolio."
    )


# ==========================================================
# 3. ALPACA MARKET DATA
# ==========================================================
@st.cache_data(ttl=60, show_spinner=False)
def fetch_alpaca_market_data(api_key, secret_key):
    """Fetch latest IEX trades and quotes. This is not the SIP consolidated feed."""
    headers = {
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": secret_key,
    }
    params = {
        "symbols": ",".join(ALPACA_SYMBOLS),
        "feed": "iex",
    }

    trade_response = requests.get(
        f"{ALPACA_DATA_URL}/trades/latest",
        headers=headers,
        params=params,
        timeout=20,
    )
    quote_response = requests.get(
        f"{ALPACA_DATA_URL}/quotes/latest",
        headers=headers,
        params=params,
        timeout=20,
    )

    trade_response.raise_for_status()
    quote_response.raise_for_status()

    trades = trade_response.json().get("trades", {})
    quotes = quote_response.json().get("quotes", {})

    rows = []
    for symbol in ALPACA_SYMBOLS:
        trade = trades.get(symbol, {})
        quote = quotes.get(symbol, {})

        trade_price = trade.get("p")
        bid = quote.get("bp")
        ask = quote.get("ap")

        if trade_price is not None:
            price = float(trade_price)
            price_type = "Latest IEX trade"
            timestamp = trade.get("t")
        elif bid and ask and float(bid) > 0 and float(ask) > 0:
            price = (float(bid) + float(ask)) / 2
            price_type = "IEX bid/ask midpoint"
            timestamp = quote.get("t")
        else:
            price = None
            price_type = "No usable quote/trade"
            timestamp = None

        rows.append({
            "Ticker": symbol,
            "Latest price (USD)": price,
            "Bid (USD)": float(bid) if bid is not None else None,
            "Ask (USD)": float(ask) if ask is not None else None,
            "Data type": price_type,
            "Timestamp (UTC)": timestamp,
        })

    return pd.DataFrame(rows)


def market_data_panel():
    st.divider()
    st.header("Market Data Monitor")
    st.write(
        "Latest available market observations for publicly traded holdings, "
        "retrieved from Alpaca's IEX feed."
    )

    try:
        api_key = st.secrets["ALPACA_API_KEY"]
        secret_key = st.secrets["ALPACA_SECRET_KEY"]
    except Exception:
        st.warning(
            "Alpaca credentials were not found. Add ALPACA_API_KEY and "
            "ALPACA_SECRET_KEY under Streamlit app Settings → Secrets."
        )
        return

    if not api_key or not secret_key:
        st.warning("Alpaca credentials are empty. Check Streamlit Secrets.")
        return

    try:
        with st.spinner("Retrieving latest available market data..."):
            market_df = fetch_alpaca_market_data(api_key, secret_key)

        if market_df.empty:
            st.info("Alpaca returned no market observations.")
        else:
            display_df = market_df.copy()
            display_df["Latest price (USD)"] = display_df["Latest price (USD)"].map(
                lambda x: f"${x:,.4f}" if pd.notna(x) else "Unavailable"
            )
            display_df["Bid (USD)"] = display_df["Bid (USD)"].map(
                lambda x: f"${x:,.4f}" if pd.notna(x) else "—"
            )
            display_df["Ask (USD)"] = display_df["Ask (USD)"].map(
                lambda x: f"${x:,.4f}" if pd.notna(x) else "—"
            )
            st.dataframe(display_df, use_container_width=True, hide_index=True)

            st.caption(
                "Feed: IEX. This is not the consolidated US market (SIP) feed. "
                "The latest observation may be delayed or from an earlier session, "
                "especially outside market hours or on market holidays. Check each "
                "UTC timestamp before interpreting a value as current."
            )

            available = market_df["Latest price (USD)"].notna().sum()
            st.metric("Public tickers with a returned price", f"{available}/{len(ALPACA_SYMBOLS)}")

    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else "unknown"
        st.error(
            f"Alpaca rejected the market-data request (HTTP {status}). "
            "Check the API credentials and your Alpaca market-data access."
        )
        st.caption("The API response is not displayed to avoid exposing account details.")
    except requests.RequestException:
        st.error(
            "Could not reach Alpaca. Check the deployment connection and try again."
        )
    except Exception as error:
        st.error(f"Market-data integration error: {type(error).__name__}.")
        st.caption("Check Streamlit app logs for technical details.")

    st.info(
        "**Coverage note:** SPCX is intentionally excluded because this app does "
        "not yet have a verified public-market ticker/data mapping for that holding. "
        "USD cash is treated as cash, not a traded security."
    )


# ==========================================================
# 4. SIDEBAR AND LOAD PRODUCT
# ==========================================================
st.sidebar.title("🔍 ETFT X-Ray")
st.sidebar.caption("Portfolio intelligence and analysis")

selected_etft = st.sidebar.selectbox(
    "Select an ETFT",
    options=list(ETFT_DATA.keys()),
    format_func=lambda x: ETFT_DATA[x]["name"],
)

st.sidebar.divider()
st.sidebar.markdown("### Data information")
st.sidebar.caption("Holdings dataset: historical snapshot")
st.sidebar.caption(f"Snapshot date: {SNAPSHOT_DATE}")
st.sidebar.caption("Market observations: Alpaca IEX feed, when available")

try:
    df = load_holdings(selected_etft)
    metrics = calculate_metrics(df)
except Exception as error:
    st.error(f"Data processing error: {error}")
    st.stop()

product = ETFT_DATA[selected_etft]


# ==========================================================
# 5. HEADER AND PORTFOLIO OVERVIEW
# ==========================================================
st.title("🔍 ETFT X-Ray")
st.caption("See beyond the token. Understand the portfolio.")

st.info(
    f"**{product['name']} ({selected_etft})**\n\n"
    f"Holdings snapshot: {product['snapshot']}. This is not live Alloco portfolio data.\n\n"
    "Independent community tool. Not financial advice."
)

if "NVDA" not in df["ticker"].values:
    st.warning(
        "This snapshot contains no NVIDIA (NVDA) stock. The product follows "
        "NVIDIA's disclosed investments in other companies; it should not be "
        "confused with direct ownership of NVIDIA shares."
    )

st.header("Portfolio Overview")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Invested assets", f"{metrics['invested']:.2f}%")
c2.metric("Cash allocation", f"{metrics['cash']:.2f}%")
c3.metric("Top two holdings", f"{metrics['top_two_portfolio']:.2f}%")
c4.metric("Effective holdings", f"{metrics['effective_holdings']:.2f}")

st.caption(
    f"Original listed weights: {metrics['total_weight']:.2f}%. "
    "Calculations normalize rounded weights to 100%."
)


# ==========================================================
# 6. MARKET DATA MONITOR
# ==========================================================
market_data_panel()


# ==========================================================
# 7. INVESTMENT ALLOCATION
# ==========================================================
st.divider()
st.header("Investment Allocation")
investment = st.number_input(
    "How much would you like to analyse? (USDC)",
    min_value=100.0,
    max_value=1_000_000.0,
    value=100.0,
    step=50.0,
)

allocation = calculate_allocation(df, investment)

fig = px.bar(
    allocation.sort_values("allocation", ascending=True),
    x="allocation",
    y="ticker",
    orientation="h",
    text="allocation",
    color="allocation",
    color_continuous_scale="Blues",
    hover_data=["name", "weight"],
)
fig.update_traces(texttemplate="%{text:.2f}", textposition="outside", cliponaxis=False)
fig.update_layout(
    title="Portfolio Allocation",
    xaxis_title="Allocation (USDC)",
    yaxis_title="Asset",
    showlegend=False,
    margin=dict(l=10, r=35, t=55, b=10),
)
st.plotly_chart(fig, use_container_width=True)

display_allocation = allocation[["ticker", "name", "weight", "allocation"]].copy()
display_allocation.columns = [
    "Ticker", "Asset", "Original Weight (%)", "Allocation (USDC)"
]
st.dataframe(display_allocation.round(4), use_container_width=True, hide_index=True)


# ==========================================================
# 8. CONCENTRATION ANALYSIS
# ==========================================================
st.divider()
st.header("Portfolio Concentration Analysis")
st.write("We examine how portfolio weights are distributed across invested assets.")

col1, col2 = st.columns(2)
col1.metric("HHI", f"{metrics['hhi']:.4f}")
col2.metric("Effective holdings", f"{metrics['effective_holdings']:.2f}")

st.write(f"Top two holdings: {metrics['top_two_names']}")
st.write(f"Combined share of total portfolio: {metrics['top_two_portfolio']:.2f}%")
st.write(f"Combined share of invested assets: {metrics['top_two_invested']:.2f}%")

with st.expander("Understand the mathematics"):
    st.markdown(
        """
        **Herfindahl-Hirschman Index (HHI)**

        HHI = w1² + w2² + ... + wn²

        **Effective number of holdings**

        Effective holdings = 1 / HHI

        This estimates how many equally weighted holdings would produce the
        same concentration. It does not measure every dimension of investment risk.
        """
    )


# ==========================================================
# 9. HYPOTHETICAL PRICE STRESS TEST
# ==========================================================
st.divider()
st.header("Interactive Price Stress Test")
st.write(
    "Explore hypothetical price movements and observe their effect on a "
    "portfolio value calculated from the saved holdings weights."
)

price_changes = {}
stock_assets = df[df["ticker"] != "USD"]

with st.expander("Adjust individual asset price movements", expanded=True):
    for _, row in stock_assets.iterrows():
        price_changes[row["ticker"]] = st.slider(
            f"{row['name']} ({row['ticker']})",
            min_value=-100,
            max_value=100,
            value=0,
            step=1,
            key=f"move_{row['ticker']}",
        )

simulation = simulate_portfolio(df, investment, price_changes)
s1, s2, s3 = st.columns(3)
s1.metric("Initial value", f"{investment:.2f} USDC")
s2.metric("Simulated value", f"{simulation['new_value']:.2f} USDC")
s3.metric(
    "Profit / Loss",
    f"{simulation['profit_loss']:+.2f} USDC",
    f"{simulation['percentage_change']:+.2f}%",
)
st.caption(
    "Illustrative scenario only. This is not calculated from live Alpaca prices "
    "or actual units held. It assumes cash remains unchanged and ignores fees, "
    "rebalancing, trading costs and timing."
)


# ==========================================================
# 10. FEE ESTIMATOR
# ==========================================================
st.divider()
st.header("Illustrative Investment Cost Estimator")
holding_days = st.number_input(
    "How many days do you plan to hold?",
    min_value=0,
    max_value=3650,
    value=30,
    step=1,
)
fees = calculate_fees(investment, holding_days)

f1, f2, f3 = st.columns(3)
f1.metric("Assumed management fee", f"{fees['management_fee']:.4f} USDC")
f2.metric("Assumed redemption fee", f"{fees['redemption_fee']:.4f} USDC")
f3.metric("Illustrative total", f"{fees['total_fees']:.4f} USDC")

st.warning(
    "These fee rates are unverified prototype assumptions, not confirmed NDC fees: "
    f"{ANNUAL_MANAGEMENT_FEE:.2f}% annual management fee and "
    f"{ASSUMED_REDEMPTION_FEE:.2f}% redemption fee below "
    f"{REDEMPTION_THRESHOLD_DAYS} days (0% thereafter). Confirm actual fees in "
    "the official NDC terms. Gas and execution costs are excluded."
)


# ==========================================================
# 11. PORTFOLIO INTELLIGENCE
# ==========================================================
st.divider()
st.header("Portfolio Intelligence")
st.write(generate_portfolio_reading(metrics))


# ==========================================================
# 12. EXPORT
# ==========================================================
st.divider()
st.header("Export Portfolio Analysis")
export_df = allocation[["ticker", "name", "weight", "allocation"]].copy()
csv_data = export_df.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Portfolio Analysis (CSV)",
    data=csv_data,
    file_name=f"{selected_etft}_portfolio_analysis.csv",
    mime="text/csv",
)


# ==========================================================
# 13. DISCLOSURES
# ==========================================================
st.divider()
st.header("Important Information")
st.markdown(
    """
    - Holdings are based on a historical snapshot, not a live Alloco feed.
    - Alpaca market observations are supplementary security-level data.
    - The IEX feed is not the consolidated US market (SIP) feed.
    - A latest trade or quote may be delayed or from an earlier session.
    - Market prices do not independently establish ETFT NAV or redemption value.
    - Portfolio calculations use normalized snapshot weights.
    - Stress tests are hypothetical, not predictions or actual historical returns.
    - Effective holdings measure concentration, not complete risk.
    - Investment cost estimates use unverified assumptions.
    - This independent community project does not execute investments.
    - It is not affiliated with or endorsed by NVIDIA.
    """
)

st.caption(f"Holdings data reference: {DATA_SOURCE}")
st.caption("ETFT X-Ray | Independent Portfolio Intelligence Tool")
