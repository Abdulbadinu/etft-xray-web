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
    initial_sidebar_state="collapsed",
)

APP_NAME = "ETFT X-Ray"
SNAPSHOT_DATE = "1 January 2027"
DATA_SOURCE = (
    "NDC Product Specification v1.2, revised 26 November 2026, "
    "and holdings snapshot copied from the Alloco application."
)

ALPACA_DATA_URL = "https://data.alpaca.markets/v2/stocks"
ALPACA_SYMBOLS = ["INTC", "CRWV", "COHR", "SNPS", "NOK"]

ETFT_DATA = {
    "NDC": {
        "name": "NVIDIA Corp. ETFT",
        "snapshot": SNAPSHOT_DATE,
        "holdings": [
            ("SPCX", "Space Exploration Technologies (Class A)", "SpaceX", 41.10),
            ("INTC", "Intel", "Intel", 35.33),
            ("CRWV", "CoreWeave (Class A)", "CoreWeave", 8.85),
            ("USD", "Cash", "Cash", 5.25),
            ("COHR", "Coherent", "Coherent", 4.58),
            ("SNPS", "Synopsys", "Synopsys", 3.36),
            ("NOK", "Nokia", "Nokia", 1.49),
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
        columns=["ticker", "name", "short_name", "weight"],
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
    """Fetch latest IEX trades and quotes. IEX is not the consolidated SIP feed."""
    headers = {
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": secret_key,
    }
    params = {"symbols": ",".join(ALPACA_SYMBOLS), "feed": "iex"}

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
        trade = trades.get(symbol) or {}
        quote = quotes.get(symbol) or {}

        trade_price = trade.get("p")
        bid_raw = quote.get("bp")
        ask_raw = quote.get("ap")
        bid = float(bid_raw) if bid_raw is not None and float(bid_raw) > 0 else None
        ask = float(ask_raw) if ask_raw is not None and float(ask_raw) > 0 else None

        if trade_price is not None and float(trade_price) > 0:
            price = float(trade_price)
            price_type = "Latest IEX trade"
            timestamp = trade.get("t")
        elif bid is not None and ask is not None:
            price = (bid + ask) / 2
            price_type = "IEX bid/ask midpoint"
            timestamp = quote.get("t")
        else:
            price = None
            price_type = "No usable trade/quote"
            timestamp = None

        rows.append({
            "Ticker": symbol,
            "Latest price (USD)": price,
            "Bid (USD)": bid,
            "Ask (USD)": ask,
            "Data type": price_type,
            "Timestamp (UTC)": timestamp,
        })

    return pd.DataFrame(rows)


def observation_status(timestamp):
    if not timestamp or pd.isna(timestamp):
        return "Unavailable"
    try:
        observed = pd.to_datetime(timestamp, utc=True)
        age_seconds = (pd.Timestamp.now(tz="UTC") - observed).total_seconds()
        if age_seconds < -60:
            return "Timestamp in future — verify"
        if age_seconds <= 15 * 60:
            return "Recent observation"
        if age_seconds <= 24 * 60 * 60:
            return "Earlier observation"
        return "Older session"
    except Exception:
        return "Timestamp unavailable"


def market_data_panel():
    st.divider()
    st.header("Market Data Monitor")
    st.write(
        "Latest available observations for publicly traded holdings, "
        "retrieved from Alpaca's IEX feed."
    )

    refresh_col, status_col = st.columns([1, 3])
    with refresh_col:
        if st.button("↻ Refresh market data", use_container_width=True):
            fetch_alpaca_market_data.clear()
            st.rerun()
    with status_col:
        st.caption("Automatic cache: 60 seconds. Refresh requests a new observation.")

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
        with st.spinner("Retrieving latest available market observations..."):
            market_df = fetch_alpaca_market_data(api_key, secret_key)

        if market_df.empty:
            st.info("Alpaca returned no market observations.")
            return

        display_df = market_df.copy()
        display_df["Observation status"] = display_df["Timestamp (UTC)"].apply(observation_status)

        for column in ["Latest price (USD)", "Bid (USD)", "Ask (USD)"]:
            display_df[column] = display_df[column].apply(
                lambda value: f"${value:,.4f}" if pd.notna(value) and value > 0 else "N/A"
            )

        display_df["Timestamp (UTC)"] = display_df["Timestamp (UTC)"].fillna("N/A")
        st.dataframe(display_df, use_container_width=True, hide_index=True)

        available = market_df["Latest price (USD)"].notna().sum()
        st.metric("Public tickers with a returned price", f"{available}/{len(ALPACA_SYMBOLS)}")

        st.caption(
            "Feed: IEX, not the consolidated US market (SIP) feed. A returned price "
            "is the latest observation available from this feed, not necessarily a "
            "current executable price. Timestamps are UTC."
        )
        st.info(
            "**Coverage:** SPCX is excluded because this app has no verified public-market "
            "ticker/data mapping for that holding. USD is treated as cash, not a traded security."
        )
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else "unknown"
        st.error(
            f"Alpaca rejected the market-data request (HTTP {status}). "
            "Check the API credentials and market-data access."
        )
    except requests.RequestException:
        st.error("Could not reach Alpaca. Check the deployment connection and try again.")
    except Exception as error:
        st.error(f"Market-data integration error: {type(error).__name__}.")
        st.caption("Check Streamlit app logs for technical details.")


# ==========================================================
# 4. SIDEBAR AND LOAD PRODUCT
# ==========================================================
st.sidebar.title("🔍 ETFT X-Ray")
st.sidebar.caption("Portfolio intelligence and analysis")
selected_etft = st.sidebar.selectbox(
    "Select an ETFT",
    options=list(ETFT_DATA.keys()),
    format_func=lambda symbol: ETFT_DATA[symbol]["name"],
)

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

st.subheader(f"{product['name']} ({selected_etft})")
st.caption(
    f"Independent community analysis · Holdings snapshot: {product['snapshot']} · "
    "Not live Alloco portfolio data."
)

if "NVDA" not in df["ticker"].values:
    with st.expander("About this portfolio's NVIDIA connection"):
        st.write(
            "This snapshot contains no NVIDIA (NVDA) stock. It represents disclosed "
            "investments associated with NVIDIA and should not be confused with direct "
            "ownership of NVIDIA shares."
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
    "Analysis amount (USDC)",
    min_value=100.0,
    max_value=1_000_000.0,
    value=100.0,
    step=50.0,
)

allocation = calculate_allocation(df, investment)
chart_df = allocation.sort_values("allocation", ascending=True).copy()
fig = px.bar(
    chart_df,
    x="allocation",
    y="short_name",
    orientation="h",
    text="allocation",
    hover_data={"ticker": True, "name": True, "weight": ":.2f", "allocation": ":.2f"},
)
fig.update_traces(
    texttemplate="%{text:.2f}",
    textposition="outside",
    cliponaxis=False,
)
fig.update_layout(
    title="Portfolio Allocation",
    xaxis_title="Allocation (USDC)",
    yaxis_title="",
    showlegend=False,
    coloraxis_showscale=False,
    height=390,
    margin=dict(l=10, r=45, t=55, b=35),
    uniformtext_minsize=9,
    uniformtext_mode="hide",
)
fig.update_xaxes(rangemode="tozero")
st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

display_allocation = allocation[["ticker", "short_name", "weight", "allocation"]].copy()
display_allocation.columns = ["Ticker", "Asset", "Original weight (%)", "Allocation (USDC)"]
display_allocation["Original weight (%)"] = display_allocation["Original weight (%)"].map(lambda x: f"{x:.2f}")
display_allocation["Allocation (USDC)"] = display_allocation["Allocation (USDC)"].map(lambda x: f"{x:.2f}")
st.dataframe(display_allocation, use_container_width=True, hide_index=True)

# ==========================================================
# 8. CONCENTRATION ANALYSIS
# ==========================================================
st.divider()
st.header("Portfolio Concentration Analysis")
st.write("How portfolio weights are distributed across invested assets.")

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

        This estimates how many equally weighted invested holdings would produce
        the same concentration. It does not measure every dimension of investment risk.
        """
    )

# ==========================================================
# 9. HYPOTHETICAL PRICE STRESS TEST
# ==========================================================
st.divider()
st.header("Interactive Price Stress Test")
st.write(
    "Explore hypothetical percentage changes and their effect on a portfolio "
    "value estimated from the saved holdings weights."
)

price_changes = {}
stock_assets = df[df["ticker"] != "USD"]
with st.expander("Adjust individual asset price movements", expanded=False):
    for _, row in stock_assets.iterrows():
        price_changes[row["ticker"]] = st.slider(
            f"{row['short_name']} ({row['ticker']})",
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
# 10. PORTFOLIO INTELLIGENCE
# ==========================================================
st.divider()
st.header("Portfolio Intelligence")
st.write(generate_portfolio_reading(metrics))

# ==========================================================
# 11. EXPORT
# ==========================================================
st.divider()
st.header("Export Portfolio Analysis")
export_df = allocation[["ticker", "name", "weight", "allocation"]].copy()
export_df.columns = ["Ticker", "Asset", "Original weight (%)", "Allocation (USDC)"]
csv_data = export_df.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Portfolio Analysis (CSV)",
    data=csv_data,
    file_name=f"{selected_etft}_portfolio_analysis.csv",
    mime="text/csv",
)

# ==========================================================
# 12. DISCLOSURES
# ==========================================================
st.divider()
st.header("Important Information")
st.markdown(
    """
    - Holdings are based on a historical snapshot, not a live Alloco feed.
    - Alpaca IEX observations are supplementary security-level market data, not the consolidated SIP feed.
    - A latest trade or quote may be delayed or from an earlier session.
    - Market prices do not independently establish ETFT NAV or redemption value.
    - Portfolio calculations use normalized snapshot weights.
    - Stress tests are hypothetical, not predictions or actual historical returns.
    - Effective holdings measure concentration, not complete risk.
    - This independent community project does not execute investments.
    - It is not affiliated with or endorsed by NVIDIA.
    - This tool is for information and education, not investment advice.
    """
)
st.caption(f"Holdings data reference: {DATA_SOURCE}")
st.caption("ETFT X-Ray | Independent Portfolio Intelligence Tool")
