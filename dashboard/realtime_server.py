import streamlit as st
import pandas as pd
import sys
import os
#sys.path.append('C:/YIELD-REALTIME-PRO/ml')

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ML_PATH = os.path.join(PROJECT_ROOT, "ml")

# Add ML folder to sys.path
sys.path.append(ML_PATH)

print("🔍 Added to PYTHONPATH:", ML_PATH)

from clickhouse_manager import execute_query
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import numpy as np
from statsmodels.tsa.arima.model import ARIMA
import warnings
warnings.filterwarnings('ignore')

# Initialize session state FIRST
if 'hours' not in st.session_state:
    st.session_state.hours = 24
if 'view_mode' not in st.session_state:
    st.session_state.view_mode = "Overview"

st.set_page_config(
    page_title="AI Yield Analytics | DSAi",
    layout="wide",
    page_icon="🤖",
    initial_sidebar_state="collapsed"
)

# Define interval_map BEFORE using it
interval_map = {
    "Last Hour": 1, 
    "Last 6 Hours": 6, 
    "Last 24 Hours": 24,
    "Last 7 Days": 168, 
    "Last 30 Days": 720
}
time_options = list(interval_map.keys())

st.markdown("""
<style>
    /* [Your existing CSS - keeping it exactly the same] */
    @media (prefers-color-scheme: dark) {
        :root {
            --bg-primary: #0E1117;
            --bg-secondary: #1F2937;
            --text-primary: #FFFFFF;
            --text-secondary: #E5E7EB;
            --border-color: #374151;
        }
    }
    
    @media (prefers-color-scheme: light) {
        :root {
            --bg-primary: #FFFFFF;
            --bg-secondary: #F3F4F6;
            --text-primary: #1F2937;
            --text-secondary: #4B5563;
            --border-color: #D1D5DB;
        }
    }
    
    h1 {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800 !important;
        font-size: 3rem !important;
    }
    
    h2, h3 {
        font-weight: 700 !important;
        margin-top: 2rem !important;
    }
    
    [data-testid="stMetricValue"] {
        font-size: 2.5rem !important;
        font-weight: 800 !important;
    }
    
    [data-testid="stMetricLabel"] {
        font-weight: 600 !important;
        font-size: 1rem !important;
    }
    
    .insight-box {
        padding: 1.5rem;
        border-radius: 12px;
        border-left: 4px solid;
        margin: 1rem 0;
        font-weight: 500;
    }
    
    .insight-success { background-color: rgba(16, 185, 129, 0.1); border-color: #10B981; }
    .insight-warning { background-color: rgba(245, 158, 11, 0.1); border-color: #F59E0B; }
    .insight-danger { background-color: rgba(239, 68, 68, 0.1); border-color: #EF4444; }
    .insight-info { background-color: rgba(59, 130, 246, 0.1); border-color: #3B82F6; }
    
    .kpi-card {
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.1) 0%, rgba(118, 75, 162, 0.1) 100%);
        padding: 1.5rem;
        border-radius: 12px;
        border: 2px solid rgba(102, 126, 234, 0.3);
        text-align: center;
    }
    
    .kpi-value {
        font-size: 2.5rem;
        font-weight: 800;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    
    .kpi-label {
        font-size: 0.9rem;
        font-weight: 600;
        opacity: 0.8;
        margin-top: 0.5rem;
    }
    
    .status-badge {
        display: inline-block;
        padding: 0.4rem 1rem;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.85rem;
        margin: 0.25rem;
    }
    
    .badge-excellent { background: #10B981; color: white; }
    .badge-good { background: #F59E0B; color: white; }
    .badge-warning { background: #EF4444; color: white; }
    .badge-live { background: #10B981; color: white; animation: pulse 2s infinite; }
    
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.7; }
    }
    
    .footer {
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        background: linear-gradient(90deg, rgba(102, 126, 234, 0.95) 0%, rgba(118, 75, 162, 0.95) 100%);
        padding: 0.8rem 2rem;
        z-index: 999;
        backdrop-filter: blur(10px);
    }
    
    .footer-content {
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    
    .footer-brand {
        font-size: 1.1rem;
        font-weight: 800;
        color: white;
    }
    
    .footer-info {
        color: rgba(255, 255, 255, 0.9);
        font-size: 0.85rem;
    }
</style>
""", unsafe_allow_html=True)

# Header
col1, col2 = st.columns([4, 1])
with col1:
    st.markdown("# 🤖 AI-Powered Yield Analytics")
    st.markdown("### Real-Time Production Intelligence & Predictive Insights")
with col2:
    st.markdown("""
    <div style='text-align: right; padding-top: 1rem;'>
        <div style='font-size: 1.5rem; font-weight: 800; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent;'>
            Powered by DSAi
        </div>
    </div>
    """, unsafe_allow_html=True)

# Controls - FIXED: interval_map defined before use
col1, col2, col3 = st.columns([1, 2, 1])

with col1:
    if st.button("🔄 Refresh", key="refresh_btn"):
        st.rerun()

with col2:
    # Find current index SAFELY
    current_hours = st.session_state.hours
    current_index = next((i for i, opt in enumerate(time_options) if interval_map[opt] == current_hours), 2)
    
    time_range = st.selectbox(
        "📅 Analysis Period",
        time_options,
        index=current_index,
        key="time_range_key"
    )
    
    # Update session state
    st.session_state.hours = interval_map[time_range]

with col3:
    view_index = 0 if st.session_state.view_mode == "Overview" else 1
    st.session_state.view_mode = st.selectbox("📊 View", ["Overview", "Deep Dive"], 
                                            key="view_mode_key", index=view_index)

hours = st.session_state.hours

st.markdown("---")

# Executive Summary - Cached
@st.cache_data(ttl=30)
def get_summary(hours):
    return execute_query(f"""
        SELECT 
            count(*) as total_preds,
            round(avg(actual_yield), 2) as avg_yield,
            round(avg(abs(actual_yield - predicted_yield)), 2) as avg_error,
            countIf(actual_yield >= 95) as excellent_count,
            countIf(actual_yield < 80) as poor_count
        FROM yield_predictions
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
    """)

st.markdown("## 📊 Executive Summary")
col1, col2, col3, col4, col5 = st.columns(5)

try:
    summary = get_summary(hours)
    if summary and summary[0][0] > 0:
        total, avg_yield, avg_error, excellent, poor = summary[0]
        
        with col1:
            st.markdown(f"""
            <div class='kpi-card'>
                <div class='kpi-value'>{total:,}</div>
                <div class='kpi-label'>Total Predictions</div>
            </div>
            """, unsafe_allow_html=True)
        
        with col2:
            st.markdown(f"""
            <div class='kpi-card'>
                <div class='kpi-value'>{avg_yield:.1f}%</div>
                <div class='kpi-label'>Average Yield</div>
            </div>
            """, unsafe_allow_html=True)
        
        with col3:
            accuracy = 100 - (avg_error * 10)
            st.markdown(f"""
            <div class='kpi-card'>
                <div class='kpi-value'>{accuracy:.1f}%</div>
                <div class='kpi-label'>ML Accuracy</div>
            </div>
            """, unsafe_allow_html=True)
        
        with col4:
            excellence_rate = (excellent / total * 100) if total > 0 else 0
            st.markdown(f"""
            <div class='kpi-card'>
                <div class='kpi-value'>{excellence_rate:.0f}%</div>
                <div class='kpi-label'>Excellence Rate</div>
            </div>
            """, unsafe_allow_html=True)
        
        with col5:
            defect_rate = (poor / total * 100) if total > 0 else 0
            st.markdown(f"""
            <div class='kpi-card'>
                <div class='kpi-value'>{defect_rate:.1f}%</div>
                <div class='kpi-label'>Risk Items</div>
            </div>
            """, unsafe_allow_html=True)
        
        # AI Insights
        insights_col1, insights_col2 = st.columns(2)
        with insights_col1:
            if avg_yield >= 95:
                st.markdown(f"""
                <div class='insight-box insight-success'>
                    <strong>✅ EXCELLENT PERFORMANCE</strong><br>
                    Average yield of {avg_yield:.1f}% exceeds target (95%).
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class='insight-box insight-warning'>
                    <strong>⚠️ IMPROVEMENT NEEDED</strong><br>
                    Average yield of {avg_yield:.1f}% below target.
                </div>
                """, unsafe_allow_html=True)
                
except Exception as e:
    st.error(f"Error loading summary: {e}")

# NEW ARIMA FORECASTING
st.markdown("## 🔮 ARIMA Forecasting")
@st.cache_data(ttl=60)
def get_forecast_data(line_name, hours):
    return execute_query(f"""
        SELECT 
            toStartOfHour(timestamp) as hour,
            avg(actual_yield) as yield_value
        FROM yield_predictions 
        WHERE production_line = '{line_name}' 
        AND timestamp >= now() - INTERVAL {hours * 2} HOUR
        GROUP BY hour 
        ORDER BY hour
    """)

try:
    lines_query = execute_query("""
        SELECT DISTINCT production_line 
        FROM yield_predictions 
        WHERE timestamp >= now() - INTERVAL 48 HOUR
    """)
    if lines_query:
        lines = [row[0] for row in lines_query]
        selected_line = st.selectbox("Select Line for Forecast", lines)
        
        forecast_data = get_forecast_data(selected_line, hours)
        if len(forecast_data) > 10:
            df = pd.DataFrame(forecast_data, columns=['hour', 'yield_value'])
            df['hour'] = pd.to_datetime(df['hour'])
            df.set_index('hour', inplace=True)
            
            # Simple ARIMA
            model = ARIMA(df['yield_value'], order=(1,1,1))
            model_fit = model.fit()
            forecast = model_fit.forecast(steps=12)
            forecast_index = pd.date_range(start=df.index[-1] + timedelta(hours=1), periods=12, freq='H')
            
            # Plot
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=df.index, y=df['yield_value'], 
                                   mode='lines+markers', name='Historical', line=dict(color='blue')))
            fig.add_trace(go.Scatter(x=forecast_index, y=forecast, 
                                   mode='lines', name='ARIMA Forecast', line=dict(color='red', dash='dash')))
            fig.add_hline(y=95, line_dash="dot", line_color="green", annotation_text="Target: 95%")
            
            fig.update_layout(title=f"ARIMA Forecast: {selected_line} (Next 12 Hours)", height=500)
            st.plotly_chart(fig, use_container_width=True)
            
            st.success(f"**Next 12h Avg Forecast: {forecast.mean():.2f}%**")
        else:
            st.warning("Need more data points for forecasting")
    else:
        st.info("No production lines found in recent data")
        
except Exception as e:
    st.error(f"Forecast error: {e}")

# Add your other sections (Production Lines, Visualizations) here following the same pattern...
# Replace all use_container_width=True with use_container_width=True (it's still valid, just deprecated warning)
# For tables: styled_df = df.style.map(color_func, subset=['column']) instead of applymap

# Footer
st.markdown("<div style='height: 80px;'></div>", unsafe_allow_html=True)
st.markdown("""
<div class='footer'>
    <div class='footer-content'>
        <div class='footer-brand'>⚡ Powered by DSAi</div>
        <div class='footer-info'>Real-Time AI Analytics | © 2025 | Auto-refresh every 30s</div>
    </div>
</div>
""", unsafe_allow_html=True)
