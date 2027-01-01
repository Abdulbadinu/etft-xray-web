import pandas as pd
import streamlit as st

SNAPSHOT = "1 Jan 2027"

# Actual holdings as shown on the Alloco app (NVIDIA Corp. ETFT, symbol NDC)
HOLDINGS = [
    ("SPCX", "Space Exploration Technologies (Class A)", 41.10),
    ("INTC", "Intel", 35.33),
    ("CRWV", "CoreWeave (Class A)", 8.85),
    ("USD", "Cash", 5.25),
    ("COHR", "Coherent", 4.58),
    ("SNPS", "Synopsys", 3.36),
    ("NOK", "Nokia", 1.49),
]
EXPENSE_RATIO = 0.50  # % per year


def load():
    return pd.DataFrame(HOLDINGS, columns=["ticker", "name", "weight"])


def metrics(df):
    """Concentration of the invested (non-cash) part, plus cash share."""
    total = df["weight"].sum()
    stocks = df[df["ticker"] != "USD"]
    w = stocks["weight"] / stocks["weight"].sum()
    top = stocks.nlargest(2, "weight")
    return {
        "total": total,
        "cash": df.loc[df["ticker"] == "USD", "weight"].sum() / total * 100,
        "top_names": " and ".join(top["ticker"]),
        "top2": top["weight"].sum() / total * 100,
        "effective": 1 / (w ** 2).sum(),
        "count": len(stocks),
    }


def what_if(df, moves, money):
    """New value of `money` if each stock moves by moves[ticker] percent."""
    share = df["weight"] / df["weight"].sum()
    change = df["ticker"].map(moves).fillna(0) / 100
    return float((money * share * (1 + change)).sum())


def main():
    st.set_page_config(page_title="ETFT X-Ray", page_icon="🔍")
    st.title("🔍 ETFT X-Ray")
    st.caption("See beyond the token. Understand the portfolio.")
    st.info(f"NVIDIA Corp. ETFT (NDC). Snapshot copied from the Alloco app on {SNAPSHOT}. "
            "Not live data. Independent community tool, not financial advice.")

    df = load()
    m = metrics(df)

    if "NVDA" not in df["ticker"].values:
        st.warning("Despite the name, this snapshot holds no NVIDIA (NVDA) stock. "
                   "The product follows NVIDIA's disclosed investments in other companies.")

    a, b, c = st.columns(3)
    a.metric(f"{m['top_names']}", f"{m['top2']:.1f}%")
    b.metric("Effective stocks", f"{m['effective']:.1f} of {m['count']}")
    c.metric("Cash", f"{m['cash']:.1f}%")

    money = st.number_input("Amount to X-ray (USDC)", min_value=100.0, value=100.0, step=50.0)

    st.subheader("Where your money sits")
    df["your_money"] = df["weight"] / df["weight"].sum() * money
    st.bar_chart(df.set_index("ticker")["your_money"])
    st.dataframe(df.round(2), hide_index=True)
    st.caption(f"Listed weights add up to {m['total']:.2f}% (rounding).")

    st.subheader("Plain-language reading")
    st.write(
        f"About {m['top2']:.0f} of every 100 USDC sits in just two companies, "
        f"{m['top_names']}. Although there are {m['count']} stocks, the uneven weights make it "
        f"behave more like {m['effective']:.1f} equally sized positions. "
        "A big move in either of the top two will drive most of the result."
    )

    st.subheader("What if prices move?")
    moves = {t: st.slider(f"{t} move (%)", -50, 50, 0) for t in df["ticker"] if t != "USD"}
    new = what_if(df, moves, money)
    st.metric("Illustrative value", f"{new:.2f} USDC", f"{new - money:+.2f}")
    st.caption("Ignores fees, rebalancing, trading costs and timing.")

    st.subheader("Cost")
    st.write(f"Management fee {EXPENSE_RATIO:.2f}% a year: about "
             f"{money * EXPENSE_RATIO / 100:.2f} USDC per year on {money:.0f} USDC, "
             "if the value stays flat. Performance fee: none.")
    days = st.number_input("Days you plan to hold", min_value=0, value=30, step=1)
    rate = 0.10 if days < 90 else 0.0
    st.write(f"Redemption fee: {rate:.2f}% (about {money * rate / 100:.2f} USDC if the "
             "value stays flat). Gas and execution costs are extra.")

    st.subheader("Know before you mint")
    st.markdown(
        "- **Delayed data:** it follows NVIDIA's Form 13F, usually filed up to 45 days "
        "after quarter end.\n"
        "- **No stop-loss:** no maximum drawdown limit or capital protection.\n"
        "- **Exit:** mint and redeem only, no secondary market established. "
        "Redemptions normally settle T+1 and can be delayed.\n"
        "- **Ownership:** you hold tokens, not the underlying shares.\n"
        "- **History:** reference performance is simulated, not live results.\n"
        "- **No endorsement:** NDC is not affiliated with NVIDIA."
    )
    st.caption("Source: NDC Product Specification v1.2, revised 26 Nov 2026.")


if __name__ == "__main__":
    main()
