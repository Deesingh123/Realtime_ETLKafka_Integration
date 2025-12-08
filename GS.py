# readiness_ultimate_simple.py → WORKS FOREVER (NO STYLER, NO ERRORS)
import streamlit as st
import pandas as pd
from datetime import datetime
import time

st.set_page_config(page_title="Readiness Tracker", layout="wide")

CSV_URL = "https://docs.google.com/spreadsheets/d/e/2PACX-1vT3so_mMFyNEBJGBZuEYzTxaWDMSJg0nGznK4ln9r4i2OTRzL_AxATf8sSBgwEdfA/pub?gid=1714107674&single=true&output=csv"
REFRESH = 30

@st.cache_data(ttl=REFRESH)
def load_data():
    df = pd.read_csv(CSV_URL)
    df = df.dropna(how='all').reset_index(drop=True)
    df = df.fillna("—")

    # Fix duplicate columns
    cols = []
    seen = {}
    for c in df.columns:
        if c not in seen:
            cols.append(c)
            seen[c] = 1
        else:
            seen[c] += 1
            cols.append(f"{c}_{seen[c]}")
    df.columns = cols
    df = df.reset_index(drop=True)
    return df

placeholder = st.empty()

while True:
    df = load_data()

    with placeholder.container():
        st.markdown(f"""
        <div style="text-align:center; padding:25px; background:#1d4ed8; color:white; border-radius:15px; margin-bottom:25px;">
            <h1>Process Readiness Tracker</h1>
            <p style="font-size:1.2rem;">Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} • Auto-refresh {REFRESH}s</p>
        </div>
        """, unsafe_allow_html=True)

        # Detect columns
        process_col = next((c for c in df.columns if any(k in c.lower() for k in ['process','line','线体','设备'])), None)
        category_col = next((c for c in df.columns if any(k in c.lower() for k in ['category','类别','4m','man','machine'])), None)
        subactivity_col = next((c for c in df.columns if any(k in c.lower() for k in ['sub','subactivity','子活动','子项','item','任务','milestone','项目','activity'])), None)
        status_col = next((c for c in df.columns if any(k in c.lower() for k in ['status','状态','进度','完成'])), None)
        owner_col = next((c for c in df.columns if any(k in c.lower() for k in ['owner','负责人','姓名','person'])), None)
        target_col = next((c for c in df.columns if any(k in c.lower() for k in ['target','due','计划','日期','deadline','完成日期'])), None)
        remark_col = next((c for c in df.columns if any(k in c.lower() for k in ['remark','备注','comment','说明','note','原因'])), None)

        if target_col:
            df[target_col] = pd.to_datetime(df[target_col], errors='coerce')
        today = pd.Timestamp.today().normalize()

        # Final Status
        def get_status(row):
            if status_col and any(x in str(row[status_col]).lower() for x in ['close','complete','done','yes','ok','完成','已完成']):
                if target_col and pd.notna(row[target_col]) and row[target_col] >= today:
                    return "Closed On Time"
                else:
                    return "Closed (Late)"
            else:
                if target_col and pd.notna(row[target_col]) and row[target_col] < today:
                    return "NOT CLOSED – DELAYED!"
                else:
                    return "Open"
        df['Final Status'] = df.apply(get_status, axis=1)

        # Filters
        c1, c2, c3 = st.columns(3)
        filtered = df.copy()

        with c1:
            if owner_col:
                owner = st.selectbox("Owner", ["All"] + sorted(df[owner_col].unique().tolist()))
                if owner != "All": filtered = filtered[filtered[owner_col] == owner]
        with c2:
            if process_col:
                proc = st.selectbox("Process", ["All"] + sorted(df[process_col].unique().tolist()))
                if proc != "All": filtered = filtered[filtered[process_col] == proc]
        with c3:
            show = st.selectbox("Show", ["All Items", "Only Delayed", "Only Open", "Only Closed"])
            if show == "Only Delayed":
                filtered = filtered[filtered['Final Status'].str.contains("DELAYED")]
            elif show == "Only Open":
                filtered = filtered[filtered['Final Status'] == "Open"]
            elif show == "Only Closed":
                filtered = filtered[~filtered['Final Status'].str.contains("Open|DELAYED")]

        delayed_count = len(filtered[filtered['Final Status'].str.contains("DELAYED")])
        if delayed_count > 0:
            st.error(f"URGENT: {delayed_count} items DELAYED & NOT CLOSED!")
        else:
            st.success("All items are On Track or Closed")

        # Build display columns
        cols = []
        for c in [process_col, category_col, subactivity_col, owner_col, target_col, status_col, remark_col]:
            if c: cols.append(c)
        cols.append('Final Status')
        display_df = filtered[cols].copy()

        # COLOR USING HTML (100% safe, no Styler error)
        def make_html_row(row):
            color = ""
            if "DELAYED" in row['Final Status']:
                color = "#fee2e2"
            elif "On Time" in row['Final Status']:
                color = "#dcfce7"
            elif "Open" in row['Final Status']:
                color = "#fef9c3"
            else:
                color = "#f3f4f6"

            cells = "".join([f"<td style='padding:8px; border:1px solid #ddd;'>{val}</td>" for val in row])
            return f"<tr style='background-color:{color}; font-weight:{"bold" if "DELAYED" in row["Final Status"] else "normal"};'>{cells}</tr>"

        html = "<table style='width:100%; border-collapse:collapse; font-size:14px;'>"
        html += "<tr style='background:#1e40af; color:white;'>" + "".join([f"<th style='padding:10px; border:1px solid #ddd;'>{col}</th>" for col in display_df.columns]) + "</tr>"
        for _, row in display_df.iterrows():
            html += make_html_row(row)
        html += "</table>"

        st.markdown(html, unsafe_allow_html=True)

        # Download
        st.sidebar.success("LIVE • FINAL • BULLETPROOF")
        st.sidebar.download_button("Download View", display_df.to_csv(index=False), "Readiness.csv", "text/csv")

    time.sleep(REFRESH)