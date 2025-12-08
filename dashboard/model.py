import streamlit as st
import pandas as pd
from clickhouse_driver import Client
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import time
import numpy as np 


st.set_page_config(page_title="Yield Analytics", layout="wide", page_icon="🏭")


# --- Custom CSS for Card Effects and Theme Compatibility ---
# This CSS creates cards with subtle shadow and a lift effect on hover.
# It uses 'currentColor' which adapts to the Streamlit theme (light/dark).
st.markdown("""
<style>
/* Base card style */
.stContainer {
    padding: 10px 15px;
    border-radius: 12px;
    box-shadow: 0 4px 8px rgba(0, 0, 0, 0.1);
    transition: all 0.3s ease-in-out;
    background-color: var(--background-color); /* Streamlit background color */
}

/* Hover effect for cards */
.stContainer:hover {
    box-shadow: 0 8px 16px rgba(0, 0, 0, 0.2);
    transform: translateY(-2px);
}

/* Custom style for the footer stats */
.footer-stats {
    text-align: center;
    padding: 20px;
    border-radius: 10px;
    background: var(--secondary-background-color);
    box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.05);
}

/* Remove default metric padding for tighter layout */
[data-testid="stMetric"] {
    padding-bottom: 0 !important;
}

/* Style for the metrics text */
[data-testid="stMetricLabel"] p {
    font-size: 1.1em;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)


# --- Connection ---
@st.cache_resource
def get_client():
    """Initializes and caches the ClickHouse client connection."""
    # NOTE: Update these connection details if your ClickHouse server is different
    return Client(
        host='localhost',
        port=9000,
        user='admin',
        password='admin123',
        database='yield_db'
    )

client = get_client()



# ... (After Imports) ...

# --- Utility Functions for Theme Detection ---
def get_plotly_theme_colors():
    """Tries to return Plotly-compatible colors based on the current Streamlit theme."""
    # This is the most reliable way to check the theme base in modern Streamlit
    try:
        if st.get_option('theme.base') == 'dark':
            return 'white', 'rgba(255, 255, 255, 0.2)'
        else:
            return 'black', 'rgba(0, 0, 0, 0.2)'
    except:
        # Fallback if st.get_option fails (e.g., older Streamlit versions)
        return 'black', 'rgba(0, 0, 0, 0.2)' # Default to Light Theme colors

FONT_COLOR, GRID_COLOR = get_plotly_theme_colors() 
# --- END Theme Detection ---

# ... (Continue with get_client and main script) ...


# --- Utility Functions ---

def get_data_for_timeframe(client, timeframe):
    """Fetches yield data for a specified time interval from ClickHouse."""
    query = f"""
        SELECT timestamp, production_line, opcode, yield_rate, total_tests, total_defects, quality_flag, first_pass
        FROM yield_realtime
        WHERE timestamp >= now() - INTERVAL {timeframe} HOUR
        ORDER BY timestamp ASC
    """
    try:
        result = client.execute(query)
    except Exception as e:
        st.error(f"Error executing query: {e}")
        return pd.DataFrame()

    if not result:
        return pd.DataFrame()
    
    df = pd.DataFrame(result, columns=['timestamp', 'production_line', 'opcode', 'yield_rate', 'total_tests', 'total_defects', 'quality_flag', 'first_pass'])
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    return df

def detect_anomalies(df, window=50, n_std=2):
    """
    Calculates Simple Moving Average (SMA) and Standard Deviation bounds 
    for yield rate to simulate anomaly detection.
    """
    if len(df) < window:
        # Not enough data for rolling average, return original DF
        df['SMA'] = np.nan
        df['Upper_Bound'] = np.nan
        df['Lower_Bound'] = np.nan
        df['Anomaly'] = 0
        return df

    df_sorted = df.sort_values('timestamp').copy()
    
    # Calculate rolling metrics
    df_sorted['SMA'] = df_sorted['yield_rate'].rolling(window=window).mean()
    df_sorted['Std'] = df_sorted['yield_rate'].rolling(window=window).std()
    
    # Calculate bounds
    df_sorted['Upper_Bound'] = df_sorted['SMA'] + n_std * df_sorted['Std']
    df_sorted['Lower_Bound'] = df_sorted['SMA'] - n_std * df_sorted['Std']
    
    # Identify anomalies
    df_sorted['Anomaly'] = ((df_sorted['yield_rate'] > df_sorted['Upper_Bound']) | 
                            (df_sorted['yield_rate'] < df_sorted['Lower_Bound'])).astype(int)
    return df_sorted


# --- Main Dashboard Structure ---

# Header
st.markdown("# 🏭 Real-Time Manufacturing Yield Analytics", unsafe_allow_html=True)
st.markdown("### All Production Lines Dashboard", unsafe_allow_html=False)

# Timeframe selector and auto-refresh button
col_time, col_refresh, _ = st.columns([1, 1, 5])
time_selection = col_time.selectbox("Select Timeframe", options=[1, 3, 6, 24], index=0, format_func=lambda x: f"Last {x} Hours")

if col_refresh.button("🔄 Refresh Dashboard", help="Clear cache and reload data"):
    st.cache_resource.clear()
    st.rerun()

st.markdown("---")

# Load data based on selection
try:
    df_data = get_data_for_timeframe(client, time_selection)
    total_records = len(df_data)
    
    if total_records == 0:
        st.warning(f"⚠️ No data available for the last {time_selection} hours. Start the producer!")
        st.stop()
        
    st.success(f"✅ Connected - Displaying {total_records} records from the last {time_selection} hours.")
    all_lines = sorted(df_data['production_line'].unique().tolist())
    
except Exception as e:
    st.error(f"❌ Connection or Data Error: {e}")
    st.stop()

# --- 1. Dynamic Yield Metrics Cards (Enhanced) ---
st.markdown("## ⚡ Current Line Performance")

# Create a container for the dynamic cards with custom CSS class
with st.container():
    cols = st.columns(len(all_lines))

    # Calculate latest yield for each line in the selected timeframe
    latest_yields = df_data.loc[df_data.groupby('production_line')['timestamp'].idxmax()]
    yields_dict = latest_yields.set_index('production_line')['yield_rate'].to_dict()

    for idx, line in enumerate(all_lines):
        yield_val = yields_dict.get(line, 0)
        
        # Determine color for the metric and text/icon
# ...
        # Calculate delta relative to the 90% target (Delta is positive if yield > 90)
        delta_val = yield_val - 90
        
        # Determine color for the metric and text/icon
        if yield_val >= 90:
            # Yield is good (>= 90). We want a positive delta (green) to be 'normal'
            # and a negative delta (red) to be the default color (if yield dips slightly below 90)
            delta_color = "normal" 
            icon = "✅" if yield_val >= 95 else "🟡"
        else:
            # Yield is poor (< 90). The delta is negative.
            # When the delta is negative, 'normal' shows red. 
            # We want the color to indicate concern, so 'normal' is correct here too.
            # If you want to explicitly highlight danger, ensure the delta is always shown as red for low yield.
            delta_color = "normal" 
            icon = "🚨"

        with cols[idx]:
            # Use st.container() to apply the custom CSS card style
            with st.container(border=True): 
                st.metric(
                    f"{icon} **{line}**",
                    f"{yield_val:.1f}%",
                    # Calculate delta relative to the 90% target
                    delta=f"{delta_val:.1f}%", 
                    delta_color=delta_color
                )
# ...

st.markdown("---")

# --- 2. AI/ML Enriched Insight: Anomaly Detection ---
st.markdown("## ✨ ML Insight: Anomaly Detection (Overall Yield)")

# Apply Anomaly Detection (using the average across all lines)
df_avg = df_data.groupby('timestamp')['yield_rate'].mean().reset_index()

# Set rolling window dynamically, ensuring a minimum size
window_size = max(10, int(len(df_avg) * 0.1)) 
df_anomalies = detect_anomalies(df_avg, window=window_size)

# Create Anomaly Chart
fig_anomaly = px.line(
    df_anomalies,
    x='timestamp',
    y='yield_rate',
    title=f'Overall Avg Yield Trend with Anomaly Detection (Window: {window_size})',
    labels={'yield_rate': 'Overall Avg Yield %', 'timestamp': 'Time'},
    height=450
)

# Add SMA and Boundary Lines
fig_anomaly.add_trace(go.Scatter(x=df_anomalies['timestamp'], y=df_anomalies['SMA'], mode='lines', name='SMA', line=dict(color='orange', dash='dot')))
fig_anomaly.add_trace(go.Scatter(x=df_anomalies['timestamp'], y=df_anomalies['Upper_Bound'], mode='lines', name='Upper Bound', line=dict(color='red', dash='dash', width=1)))
fig_anomaly.add_trace(go.Scatter(x=df_anomalies['timestamp'], y=df_anomalies['Lower_Bound'], mode='lines', name='Lower Bound', line=dict(color='red', dash='dash', width=1), fill='tonexty', fillcolor='rgba(255, 0, 0, 0.1)'))

# Highlight Anomaly Points
anomalies = df_anomalies[df_anomalies['Anomaly'] == 1]
if not anomalies.empty:
    fig_anomaly.add_trace(go.Scatter(
        x=anomalies['timestamp'], 
        y=anomalies['yield_rate'], 
        mode='markers', 
        name='Anomaly', 
        marker=dict(color='red', size=8, symbol='star', line=dict(width=1, color='Black'))
    ))

# Plotly theme updates for dual mode compatibility
fig_anomaly.update_layout(
    plot_bgcolor='rgba(0,0,0,0)', 
    paper_bgcolor='rgba(0,0,0,0)',
    hovermode='x unified',
    #font_color='currentColor'
    font=dict(color=FONT_COLOR)
)

fig_anomaly.update_xaxes(gridcolor=GRID_COLOR)
fig_anomaly.update_yaxes(gridcolor=GRID_COLOR)

st.plotly_chart(fig_anomaly, use_container_width=True, key="anomaly_chart")

st.markdown("---")

# --- 3. Yield Trend and Quality Distribution ---
col_trend, col_dist = st.columns([3, 1])

# Chart 1: Yield trend for ALL lines (with enhanced Plotly style)
with col_trend:
    st.markdown("### 📈 Line Yield Trend Detail")
    
    fig = px.line(
        df_data,
        x='timestamp',
        y='yield_rate',
        color='production_line',
        title='Real-Time Yield Rate by Production Line',
        labels={'yield_rate': 'Yield %', 'timestamp': 'Time'},
        markers=True
    )
    
    # Add target line
    fig.add_hline(y=90, line_dash="dash", line_color="red",
                  annotation_text="Target: 90%", annotation_position="top right")
    
    # Plotly theme updates for dual mode compatibility
    fig.update_layout(
        height=450, 
        hovermode='x unified',
        plot_bgcolor='rgba(0,0,0,0)', 
        paper_bgcolor='rgba(0,0,0,0)',
        #font_color='currentColor' 
        font=dict(color=FONT_COLOR)
    )

    fig.update_xaxes(gridcolor=GRID_COLOR)
    fig.update_yaxes(gridcolor=GRID_COLOR)
    
    # Better line smoothness and marker style
    fig.update_traces(mode='lines+markers', marker=dict(size=5, line=dict(width=0.5, color='DarkSlateGrey')))

    st.plotly_chart(fig, use_container_width=True, key="yield_trend_chart")

# Chart 2: Quality Distribution (with better colors)
with col_dist:
    st.markdown("### 📊 Quality Distribution")
    
    df_counts = df_data.groupby('quality_flag')['quality_flag'].count().reset_index(name='Count')
    
    colors_map = {
        'EXCELLENT': "#7558df", # Green
        'GOOD': "#f97316",      # Lighter Green
        'ACCEPTABLE': '#fbbf24', # Orange
        'POOR': '#ef4444'       # Red
    }
    
    fig = px.pie(
        df_counts,
        values='Count',
        names='quality_flag',
        color='quality_flag',
        color_discrete_map=colors_map,
        #hole=.3 # Added donut hole
    )
    
    fig.update_layout(
        height=450,
        showlegend=True,
        margin=dict(l=0, r=0, t=30, b=0),
        plot_bgcolor='rgba(0,0,0,0)', 
        paper_bgcolor='rgba(0,0,0,0)',
        #font_color='white'
        font=dict(color=FONT_COLOR)
    )
    fig.update_traces(textinfo='percent+label', marker=dict(line=dict(color="#0A0000", width=1)))
    
    st.plotly_chart(fig, use_container_width=True, key="quality_pie_chart")

st.markdown("---")

# --- 4. Operations and Line Comparison ---
col_line_comp, col_op_perf = st.columns(2)

# Line Comparison Chart
with col_line_comp:
    st.markdown("### 🏭 Line Comparison (Avg Yield)")
    df_comp = df_data.groupby('production_line').agg(
        avg_yield=('yield_rate', 'mean'),
        total_tests=('total_tests', 'sum'),
        total_defects=('total_defects', 'sum')
    ).reset_index().sort_values('avg_yield', ascending=False)
    
    fig = px.bar(
        df_comp,
        x='production_line',
        y='avg_yield',
        color='avg_yield',
        color_continuous_scale='RdYlGn',
        text='avg_yield',
        hover_data=['total_tests', 'total_defects']
    )
    fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
    fig.update_layout(
        height=400, 
        showlegend=False,
        plot_bgcolor='rgba(0,0,0,0)', 
        paper_bgcolor='rgba(0,0,0,0)',
        #font_color='currentColor'
        font=dict(color=FONT_COLOR)
    )
    st.plotly_chart(fig, use_container_width=True, key="line_comparison_chart")



# Operations Performance Chart
with col_op_perf:
    st.markdown("### 🔧 Operations Performance")
    df_op_perf = df_data.groupby(['opcode', 'production_line'])['yield_rate'].mean().reset_index(name='Avg Yield')
    
    # --- FIX 1: REMOVE .head(20) TO INCLUDE ALL OPERATIONS/LINES ---
    df_op_perf = df_op_perf.sort_values('Avg Yield', ascending=False)

    fig = px.bar(
        df_op_perf,
        x='opcode',
        y='Avg Yield',
        color='production_line',
        barmode='group',
        text='Avg Yield'
    )
    fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
    fig.update_layout(
        height=400, 
        xaxis_tickangle=-45,
        plot_bgcolor='rgba(0,0,0,0)', 
        paper_bgcolor='rgba(0,0,0,0)',
        font=dict(color=FONT_COLOR)
    )
    st.plotly_chart(fig, use_container_width=True, key="operations_chart")

st.markdown("---")

# --- 5. Recent Records Table (Stylized) ---
st.markdown("### 📋 Latest Records (Top 50)")

# Use the most recent 50 records from the loaded dataframe
df_recent = df_data.sort_values('timestamp', ascending=False).head(50).rename(columns={
    'timestamp': 'Timestamp', 'production_line': 'Line', 'opcode': 'Operation', 
    'total_tests': 'Tests', 'first_pass': 'Pass', 'total_defects': 'Defects', 
    'yield_rate': 'Yield %', 'quality_flag': 'Status'
})

# Color code by status
def color_status(val):
    """Applies background color based on quality status."""
    if val == 'EXCELLENT':
        return 'background-color: #22c55e; color: white'
    elif val == 'GOOD':
        return 'background-color: #f97316; color: white'
    elif val == 'ACCEPTABLE':
        return 'background-color: #fbbf24; color: white'
    elif val == 'POOR':
        return 'background-color: #ef4444; color: white'
    return ''

# Format 'Yield %' for display
df_recent['Yield %'] = df_recent['Yield %'].apply(lambda x: f"{x:.1f}")

# Apply styling
styled_df = df_recent.style.applymap(color_status, subset=['Status'])
st.dataframe(styled_df, use_container_width=True, height=400)


# --- Footer with Stats (Styled) ---
st.markdown("---")
try:
    # Query ClickHouse for overall system statistics
    stats = client.execute("""
        SELECT
            count(*) as total,
            count(DISTINCT production_line) as lines,
            count(DISTINCT opcode) as operations,
            min(timestamp) as first_record,
            max(timestamp) as last_record
        FROM yield_realtime
    """)[0]
    
    st.markdown(f"""
    <div class='footer-stats'>
        <strong>System Statistics (All Time):</strong> &nbsp;
        Total Records: <strong>{stats[0]:,}</strong> | &nbsp;
        Active Lines: <strong>{stats[1]}</strong> | &nbsp;
        Operations: <strong>{stats[2]}</strong> | &nbsp;
        Data Range: <strong>{stats[3]}</strong> &rarr; <strong>{stats[4]}</strong>
    </div>
    <div style='text-align: center; margin-top: 15px; font-size: 1.2em; font-weight: bold; color: var(--text-color);'>
        🚀 Powered by <span style='color: #FF4B4B;'>DSAi</span>
    </div>
    """, unsafe_allow_html=True)
    
except Exception as e:
    # Fail silently if footer stats query fails
    st.info("Could not fetch overall system statistics.")
    st.markdown("""
    <div style='text-align: center; margin-top: 15px; font-size: 1.2em; font-weight: bold; color: var(--text-color);'>
        🚀 Powered by <span style='color: #FF4B4B;'>DSAi</span>
    </div>
    """, unsafe_allow_html=True)





# --- Automatic Refresh Logic ---
# Add a placeholder at the end of the script
placeholder = st.empty()

# Define the refresh interval in seconds
REFRESH_INTERVAL_SECONDS = 10 # Reruns the script every 15 seconds

with placeholder:
    # Display a message about auto-refreshing
    st.markdown(
        f"<p style='text-align: center; color: gray; font-size: small;'>Dashboard will auto-refresh in {REFRESH_INTERVAL_SECONDS} seconds...</p>", 
        unsafe_allow_html=True
    )
    # Wait for the defined interval
    time.sleep(REFRESH_INTERVAL_SECONDS)
    # Rerun the script
    st.rerun()