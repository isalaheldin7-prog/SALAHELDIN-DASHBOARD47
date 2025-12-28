import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime
import plotly.express as px
import numpy as np
import os
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm

# =========================
# Page Config
# =========================
st.set_page_config(page_title="Trading Journal PRO", layout="wide")

# =========================
# Paths
# =========================
if not os.path.exists("screenshots"):
    os.makedirs("screenshots")

# =========================
# Database
# =========================
conn = sqlite3.connect("journal.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT,
    market TEXT,
    session TEXT,
    entry REAL,
    exit REAL,
    pnl REAL,
    rr REAL,
    strategy TEXT,
    mood TEXT,
    tags TEXT,
    notes TEXT,
    screenshot TEXT
)
""")
conn.commit()

def load_data():
    return pd.read_sql("SELECT * FROM trades", conn)

df = load_data()

st.title("📊 Trading Journal PRO")

# =========================
# Sidebar Filters
# =========================
st.sidebar.header("🎛️ Filters")

if not df.empty:
    df["date"] = pd.to_datetime(df["date"])

    market_f = st.sidebar.multiselect("Market", df["market"].unique(), df["market"].unique())
    session_f = st.sidebar.multiselect("Session", df["session"].unique(), df["session"].unique())
    strategy_f = st.sidebar.multiselect("Strategy", df["strategy"].unique(), df["strategy"].unique())

    df = df[
        df["market"].isin(market_f) &
        df["session"].isin(session_f) &
        df["strategy"].isin(strategy_f)
    ]

# =========================
# Add Trade
# =========================
with st.expander("➕ Add New Trade", expanded=True):
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        date = st.date_input("Date", datetime.now().date())
        market = st.selectbox("Market", ["Forex", "Crypto", "Stocks", "Indices"])

    with c2:
        session = st.selectbox("Session", ["Asia", "London", "New York"])
        strategy = st.text_input("Strategy", "Breakout")

    with c3:
        entry = st.number_input("Entry", step=0.01)
        exit = st.number_input("Exit", step=0.01)

    with c4:
        pnl = st.number_input("PnL ($)", step=1.0)
        rr = st.number_input("R:R", step=0.1)
        mood = st.selectbox("Psychology", ["😡 Bad", "😐 Neutral", "🙂 Confident", "🔥 Peak"])

    tags = st.text_input("🏷️ Tags (comma separated)", "A+,FOMO")
    notes = st.text_area("📝 Trade Notes")

    screenshot = st.file_uploader("📷 Screenshot", type=["png", "jpg", "jpeg"])
    screenshot_path = None

    if screenshot:
        screenshot_path = f"screenshots/{datetime.now().timestamp()}_{screenshot.name}"
        with open(screenshot_path, "wb") as f:
            f.write(screenshot.getbuffer())

    if st.button("💾 Save Trade"):
        cur.execute("""
        INSERT INTO trades
        (date, market, session, entry, exit, pnl, rr, strategy, mood, tags, notes, screenshot)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(date), market, session, entry, exit,
            pnl, rr, strategy, mood,
            tags, notes, screenshot_path
        ))
        conn.commit()
        st.success("✅ Trade Saved")
        st.rerun()

# =========================
# Dashboard
# =========================
if not df.empty:
    st.divider()

    equity = df.sort_values("date")["pnl"].cumsum()
    drawdown = equity - equity.cummax()

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("💰 Net PnL", f"{df['pnl'].sum():,.2f}$")
    k2.metric("📊 Trades", len(df))
    k3.metric("✅ Winrate", f"{(df[df.pnl > 0].shape[0]/len(df)*100):.1f}%")
    k4.metric("📉 Max DD", f"{drawdown.min():,.2f}$")
    k5.metric("⚖️ Avg R:R", f"{df['rr'].mean():.2f}")

    # Equity Curve
    df_sorted = df.sort_values("date")
    df_sorted["equity"] = df_sorted["pnl"].cumsum()
    st.plotly_chart(px.line(df_sorted, x="date", y="equity", title="📈 Equity Curve"), use_container_width=True)

    # Calendar Heatmap
    daily = df.groupby(df["date"].dt.date)["pnl"].sum().reset_index()
    daily["weekday"] = pd.to_datetime(daily["date"]).dt.weekday
    daily["week"] = pd.to_datetime(daily["date"]).dt.isocalendar().week

    st.plotly_chart(
        px.density_heatmap(
            daily, x="week", y="weekday", z="pnl",
            color_continuous_scale="RdYlGn",
            title="📅 Calendar Heatmap"
        ),
        use_container_width=True
    )

    # Psychology
    st.plotly_chart(
        px.bar(df.groupby("mood")["pnl"].mean().reset_index(),
               x="mood", y="pnl", title="🧠 Psychology vs Performance"),
        use_container_width=True
    )

    # Trades Table
    st.subheader("📝 Trades Log")
    st.dataframe(df.drop(columns=["id"]), use_container_width=True)

    # Trade Details + Delete
    st.subheader("🔍 Trade Details")
    trade_id = st.selectbox("Select Trade ID", df["id"])
    trade = df[df["id"] == trade_id].iloc[0]

    st.markdown(f"**Strategy:** {trade['strategy']}")
    st.markdown(f"**Tags:** {trade['tags']}")
    st.markdown(f"**Notes:** {trade['notes']}")

    if trade["screenshot"]:
        st.image(trade["screenshot"], use_container_width=True)

    if st.button("🗑️ Delete Trade"):
        cur.execute("DELETE FROM trades WHERE id=?", (int(trade_id),))
        conn.commit()
        st.warning("Trade Deleted")
        st.rerun()

    st.download_button(
        "⬇️ Download CSV",
        df.to_csv(index=False).encode(),
        "trading_journal.csv",
        "text/csv"
    )

    # =========================
    # AI PDF (General)
    # =========================
    def generate_ai_pdf(df):
        file_name = "AI_Trading_Report.pdf"
        doc = SimpleDocTemplate(file_name, pagesize=A4)
        styles = getSampleStyleSheet()
        content = []

        net = df["pnl"].sum()
        winrate = (df[df.pnl > 0].shape[0] / len(df)) * 100
        best_day = df.loc[df["pnl"].idxmax()]["date"]
        worst_day = df.loc[df["pnl"].idxmin()]["date"]
        best_mood = df.groupby("mood")["pnl"].mean().idxmax()

        content.append(Paragraph("📊 AI Trading Performance Report", styles["Title"]))
        content.append(Spacer(1, 1*cm))
        content.append(Paragraph(f"<b>Net PnL:</b> {net:.2f} $", styles["Normal"]))
        content.append(Paragraph(f"<b>Win Rate:</b> {winrate:.1f} %", styles["Normal"]))
        content.append(Paragraph(f"<b>Best Day:</b> {best_day}", styles["Normal"]))
        content.append(Paragraph(f"<b>Worst Day:</b> {worst_day}", styles["Normal"]))
        content.append(Paragraph(f"<b>Best Psychology State:</b> {best_mood}", styles["Normal"]))
        content.append(Spacer(1, 0.7*cm))

        if winrate < 40:
            insight = "Performance weak – focus on discipline."
        elif winrate < 60:
            insight = "Average performance – improvement visible."
        else:
            insight = "Excellent performance – keep same strategy."

        content.append(Paragraph("<b>🧠 AI Insight:</b>", styles["Heading2"]))
        content.append(Paragraph(insight, styles["Normal"]))

        doc.build(content)
        return file_name

    st.subheader("🤖 AI PDF Report")
    if st.button("📄 Generate AI PDF Report"):
        pdf_file = generate_ai_pdf(df)
        with open(pdf_file, "rb") as f:
            st.download_button(
                "⬇️ Download AI PDF",
                f,
                file_name=pdf_file,
                mime="application/pdf"
            )

    # =========================
    # AI PDF Daily
    # =========================
    def generate_daily_ai_pdf(df, selected_date):
        day_df = df[df["date"].dt.date == selected_date]
        if day_df.empty:
            return None

        file_name = f"AI_Daily_Report_{selected_date}.pdf"
        doc = SimpleDocTemplate(file_name, pagesize=A4)
        styles = getSampleStyleSheet()
        content = []

        total_pnl = day_df["pnl"].sum()
        wins = day_df[day_df["pnl"] > 0].shape[0]
        losses = day_df[day_df["pnl"] <= 0].shape[0]
        dominant_mood = day_df["mood"].mode()[0]

        content.append(Paragraph("📊 AI Daily Trading Report", styles["Title"]))
        content.append(Spacer(1, 1*cm))
        content.append(Paragraph(f"<b>Date:</b> {selected_date}", styles["Normal"]))
        content.append(Paragraph(f"<b>Trades:</b> {len(day_df)}", styles["Normal"]))
        content.append(Paragraph(f"<b>Net PnL:</b> {total_pnl:.2f} $", styles["Normal"]))
        content.append(Paragraph(f"<b>Wins / Losses:</b> {wins} / {losses}", styles["Normal"]))
        content.append(Paragraph(f"<b>Dominant Psychology:</b> {dominant_mood}", styles["Normal"]))
        content.append(Spacer(1, 0.7*cm))

        if total_pnl < 0:
            insight = "Negative day – focus on discipline."
        elif wins < losses:
            insight = "Close to break-even – watch exits & risk."
        else:
            insight = "Excellent day – continue same approach."

        content.append(Paragraph("<b>🧠 AI Analysis:</b>", styles["Heading2"]))
        content.append(Paragraph(insight, styles["Normal"]))
        content.append(Spacer(1, 0.7*cm))
        content.append(Paragraph("<b>📌 Plan for Tomorrow:</b>", styles["Heading2"]))
        content.append(Paragraph(
            "• Trade only best session\n• Max 3 trades\n• Stop after 2 consecutive losses",
            styles["Normal"]
        ))

        doc.build(content)
        return file_name

    st.subheader("📅 AI Daily PDF Report")
    selected_date = st.date_input("Select Day for AI Report", datetime.now().date())
    if st.button("📄 Generate Daily AI PDF"):
        pdf = generate_daily_ai_pdf(df, selected_date)
        if pdf:
            with open(pdf, "rb") as f:
                st.download_button(
                    "⬇️ Download Daily AI PDF",
                    f,
                    file_name=pdf,
                    mime="application/pdf"
                )
        else:
            st.warning("⚠️ No trades found for this day")

else:
    st.info("No trades yet")
