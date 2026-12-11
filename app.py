"""Streamlit dashboard.  Run with:  streamlit run app.py"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from alerts import CONDITIONS
from api_client import get_provider
from config import settings
from database import Database
from monitor import Monitor

st.set_page_config(page_title="MarketPulse", page_icon="📈", layout="wide")


@st.cache_resource
def get_db(provider: str) -> Database:
    if provider == "demo":
        return Database("marketpulse_demo.db")
    return Database()


provider_name = st.sidebar.selectbox(
    "Data source", ["yahoo", "demo"], index=0 if settings.provider == "yahoo" else 1
)
db = get_db(provider_name)

st.title("📈 MarketPulse")
st.caption("Stock market monitoring & alert system")

# ---------------- Sidebar ----------------
with st.sidebar:
    st.header("Watchlist")
    new_symbol = st.text_input("Add symbol", placeholder="e.g. RELIANCE.NS")
    if st.button("Add", width="stretch") and new_symbol.strip():
        db.add_symbol(new_symbol.strip())
        st.rerun()

    watch = db.get_watchlist()
    for sym in watch:
        c1, c2 = st.columns([4, 1])
        c1.write(sym)
        if c2.button("✕", key=f"rm_{sym}"):
            db.remove_symbol(sym)
            st.rerun()

    st.divider()
    if st.button("🔄 Fetch prices now", width="stretch", type="primary"):
        if not watch:
            st.warning("Add at least one symbol first.")
        else:
            with st.spinner("Fetching..."):
                try:
                    n = Monitor(db, get_provider(provider_name)).poll_once()
                    st.success(f"Fetched {n}/{len(watch)} symbols")
                except Exception as exc:  # surface errors in UI instead of crashing
                    st.error(f"Fetch failed: {exc}")
    auto = st.checkbox("Auto refresh page (30s)")
    if auto:
        st.markdown('<meta http-equiv="refresh" content="30">', unsafe_allow_html=True)

# ---------------- Latest prices ----------------
st.subheader("Latest prices")
latest = db.latest_prices()
if latest:
    cols = st.columns(min(len(latest), 4))
    for i, row in enumerate(latest):
        pct = None
        if row["prev_close"]:
            pct = (row["price"] - row["prev_close"]) / row["prev_close"] * 100
        cols[i % len(cols)].metric(row["symbol"], f"{row['price']:,.2f}", f"{pct:+.2f}%" if pct is not None else None)
else:
    st.info("No data yet. Add symbols and click **Fetch prices now** (or use the *demo* data source).")

# ---------------- Chart ----------------
if watch:
    st.subheader("Price history")
    sel = st.selectbox("Symbol", watch)
    hist = pd.DataFrame(db.get_prices(sel))
    if hist.empty:
        st.caption("No stored prices for this symbol yet.")
    else:
        hist["ts"] = pd.to_datetime(hist["ts"])
        st.line_chart(hist.set_index("ts")["price"])
        with st.expander("Raw data"):
            st.dataframe(hist.sort_values("ts", ascending=False), width="stretch")

# ---------------- Alerts ----------------
left, right = st.columns(2)
with left:
    st.subheader("Alert rules")
    with st.form("new_rule", clear_on_submit=True):
        r_sym = st.selectbox("Symbol", watch) if watch else st.text_input("Symbol")
        r_cond = st.selectbox("Condition", CONDITIONS, help="above/below = price level; pct_up/pct_down = % move vs previous close")
        r_thr = st.number_input("Threshold", value=0.0, step=1.0)
        if st.form_submit_button("Create rule") and r_sym:
            db.add_rule(r_sym, r_cond, r_thr)
            st.rerun()

    for r in db.get_rules(active_only=False):
        c1, c2, c3 = st.columns([5, 1, 1])
        c1.write(f"#{r['id']} **{r['symbol']}** {r['condition']} {r['threshold']:g}" + ("" if r["active"] else " _(off)_"))
        if c2.button("⏯", key=f"tg_{r['id']}", help="enable/disable"):
            db.set_rule_active(r["id"], not r["active"])
            st.rerun()
        if c3.button("🗑", key=f"del_{r['id']}", help="delete"):
            db.delete_rule(r["id"])
            st.rerun()

with right:
    st.subheader("Alert history")
    alerts = db.get_alerts(50)
    if alerts:
        st.dataframe(pd.DataFrame(alerts)[["ts", "symbol", "message", "price"]], width="stretch", hide_index=True)
    else:
        st.caption("No alerts triggered yet.")
