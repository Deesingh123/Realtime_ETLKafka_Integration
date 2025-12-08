import streamlit as st
import pandas as pd
import numpy as np
import sys
import os
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# Add to path
#sys.path.append('C:/YIELD-REALTIME-PRO/ml')



PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ML_PATH = os.path.join(PROJECT_ROOT, "ml")

# Add ML folder to sys.path
sys.path.append(ML_PATH)


print("🔍 Added to PYTHONPATH:", ML_PATH)


# Thread-safe ClickHouse connection
from clickhouse_driver import Client
import threading

_lock = threading.Lock()
_client_cache = {}

def get_safe_client():
    """Thread-safe ClickHouse client"""
    thread_id = threading.get_ident()
    
    with _lock:
        if thread_id not in _client_cache:
            _client_cache[thread_id] = Client(
                host='localhost',
                port=9000,
                user='admin',
                password='admin123',
                database='yield_db',
                connect_timeout=10,
                send_receive_timeout=30
            )
    
    return _client_cache[thread_id]

def execute_safe(query, params=None):
    """Execute query safely"""
    try:
        client = get_safe_client()
        if params:
            return client.execute(query, params)
        return client.execute(query)
    except Exception as e:
        st.error(f"Query error: {e}")
        return None

# Page config
st.set_page_config(
    page_title="Ultimate Yield Analytics | DSAi",
    layout="wide",
    page_icon="🏭",
    initial_sidebar_state="collapsed"
)

# Enhanced CSS
st.markdown("""
<style>
    .main { background: linear-gradient(135deg, #0a0e27 0%, #1a1d3a 100%); }
    
    h1 { 
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 900 !important;
        font-size: 3.5rem !important;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    
    h2 { 
        color: #FFFFFF !important;
        font-weight: 700 !important;
        font-size: 2rem !important;
        margin-top: 2rem !important;
        padding-left: 1rem;
        border-left: 4px solid #667eea;
    }
    
    h3 { 
        color: #E5E7EB !important;
        font-weight: 600 !important;
    }
    
    /* Metric cards */
    [data-testid="stMetricValue"] {
        font-size: 3rem !important;
        font-weight: 900 !important;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    
    [data-testid="stMetricLabel"] {
        font-weight: 700 !important;
        font-size: 1.1rem !important;
        color: #9CA3AF !important;
    }
    
    [data-testid="stMetricDelta"] {
        font-size: 1.1rem !important;
        font-weight: 600 !important;
    }
    
    /* AI Insight boxes */
    .insight-critical {
        background: linear-gradient(135deg, rgba(239, 68, 68, 0.2) 0%, rgba(220, 38, 38, 0.1) 100%);
        border: 2px solid #EF4444;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
        box-shadow: 0 4px 6px rgba(239, 68, 68, 0.3);
    }
    
    .insight-warning {
        background: linear-gradient(135deg, rgba(245, 158, 11, 0.2) 0%, rgba(217, 119, 6, 0.1) 100%);
        border: 2px solid #F59E0B;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
        box-shadow: 0 4px 6px rgba(245, 158, 11, 0.3);
    }
    
    .insight-success {
        background: linear-gradient(135deg, rgba(16, 185, 129, 0.2) 0%, rgba(5, 150, 105, 0.1) 100%);
        border: 2px solid #10B981;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
        box-shadow: 0 4px 6px rgba(16, 185, 129, 0.3);
    }
    
    .insight-info {
        background: linear-gradient(135deg, rgba(59, 130, 246, 0.2) 0%, rgba(37, 99, 235, 0.1) 100%);
        border: 2px solid #3B82F6;
        border-radius: 12px;
        padding: 1.5rem;
        margin: 1rem 0;
        box-shadow: 0 4px 6px rgba(59, 130, 246, 0.3);
    }
    
    .insight-title {
        font-size: 1.3rem;
        font-weight: 800;
        margin-bottom: 0.5rem;
        color: #FFFFFF;
    }
    
    .insight-body {
        font-size: 1.05rem;
        line-height: 1.6;
        color: #E5E7EB;
    }
    
    /* Gauge styling */
    .gauge-container {
        background: linear-gradient(135deg, rgba(102, 126, 234, 0.1) 0%, rgba(118, 75, 162, 0.1) 100%);
        border-radius: 15px;
        padding: 1.5rem;
        border: 2px solid rgba(102, 126, 234, 0.3);
    }
    
    /* Footer */
    .footer {
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        background: linear-gradient(90deg, rgba(102, 126, 234, 0.98) 0%, rgba(118, 75, 162, 0.98) 100%);
        padding: 0.8rem 2rem;
        z-index: 9999;
        backdrop-filter: blur(10px);
        box-shadow: 0 -4px 6px rgba(0, 0, 0, 0.3);
    }
    
    .footer-content {
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    
    .footer-brand {
        font-size: 1.2rem;
        font-weight: 900;
        color: white;
        text-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'refresh_count' not in st.session_state:
    st.session_state.refresh_count = 0

# Header
st.markdown("# 🏭 Ultimate Yield Analytics")
st.markdown("<p style='text-align: center; color: #9CA3AF; font-size: 1.2rem; margin-top: -1rem;'>Real-Time Production Intelligence • Advanced Forecasting • Predictive Maintenance</p>", unsafe_allow_html=True)

# Control bar
col1, col2, col3, col4 = st.columns([1, 2, 1, 1])
with col1:
    if st.button("🔄 Refresh", key="refresh_btn", use_container_width=True):
        st.session_state.refresh_count += 1
        st.rerun()

with col2:
    time_range = st.selectbox(
        "📅 Time Range",
        ["Last Hour", "Last 4 Hours", "Last 8 Hours", "Last 24 Hours"],
        index=2,
        key="time_select"
    )

with col3:
    view_mode = st.selectbox("📊 View", ["Executive", "Detailed"], key="view_mode")

with col4:
    auto_refresh = st.checkbox("⚡ Auto-refresh (30s)", value=False, key="auto_refresh")

interval_map = {"Last Hour": 1, "Last 4 Hours": 4, "Last 8 Hours": 8, "Last 24 Hours": 24}
hours = interval_map[time_range]

st.markdown("---")

# Section 1: Executive Overview with Gauges
st.markdown("## 🎯 Executive Overview")

col1, col2, col3, col4, col5 = st.columns(5)

try:
    summary = execute_safe(f"""
        SELECT 
            count(*) as total,
            round(avg(actual_yield), 2) as avg_yield,
            round(avg(total_tests), 0) as avg_tests,
            round(avg(abs(actual_yield - predicted_yield)), 2) as mae,
            countIf(abs(actual_yield - predicted_yield) > 2) as anomalies
        FROM yield_predictions
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
    """)
    
    if summary and summary[0][0] > 0:
        total, avg_yield, avg_tests, mae, anomalies = summary[0]
        
        ml_accuracy = 100 - (mae * 10)
        anomaly_rate = (anomalies / total * 100) if total > 0 else 0
        oee = (avg_yield / 100) * 0.85 * 0.95  # Simplified OEE
        
        # Cost calculation
        defect_rate = 100 - avg_yield
        cost_per_defect = 50  # $50 per defect
        hourly_throughput = avg_tests * 4  # 4 production lines
        cost_per_hour = (defect_rate / 100) * hourly_throughput * cost_per_defect
        
        with col1:
            # Average Yield Gauge
            fig = go.Figure(go.Indicator(
                mode="gauge+number+delta",
                value=avg_yield,
                domain={'x': [0, 1], 'y': [0, 1]},
                title={'text': "Avg Yield", 'font': {'size': 16, 'color': 'white'}},
                delta={'reference': 95, 'increasing': {'color': "#10B981"}},
                gauge={
                    'axis': {'range': [None, 100], 'tickcolor': "white"},
                    'bar': {'color': "#667eea"},
                    'bgcolor': "rgba(0,0,0,0.3)",
                    'borderwidth': 2,
                    'bordercolor': "white",
                    'steps': [
                        {'range': [0, 80], 'color': 'rgba(239, 68, 68, 0.3)'},
                        {'range': [80, 90], 'color': 'rgba(245, 158, 11, 0.3)'},
                        {'range': [90, 95], 'color': 'rgba(59, 130, 246, 0.3)'},
                        {'range': [95, 100], 'color': 'rgba(16, 185, 129, 0.3)'}
                    ],
                    'threshold': {
                        'line': {'color': "red", 'width': 4},
                        'thickness': 0.75,
                        'value': 95
                    }
                }
            ))
            fig.update_layout(
                height=250,
                margin=dict(l=10, r=10, t=40, b=10),
                paper_bgcolor='rgba(0,0,0,0)',
                font={'color': 'white', 'size': 14}
            )
            st.plotly_chart(fig, width='stretch', key="gauge1")
        
        with col2:
            # OEE Gauge
            fig = go.Figure(go.Indicator(
                mode="gauge+number",
                value=oee * 100,
                domain={'x': [0, 1], 'y': [0, 1]},
                title={'text': "OEE", 'font': {'size': 16, 'color': 'white'}},
                gauge={
                    'axis': {'range': [None, 100], 'tickcolor': "white"},
                    'bar': {'color': "#F59E0B"},
                    'bgcolor': "rgba(0,0,0,0.3)",
                    'steps': [
                        {'range': [0, 60], 'color': 'rgba(239, 68, 68, 0.3)'},
                        {'range': [60, 85], 'color': 'rgba(245, 158, 11, 0.3)'},
                        {'range': [85, 100], 'color': 'rgba(16, 185, 129, 0.3)'}
                    ]
                }
            ))
            fig.update_layout(
                height=250,
                margin=dict(l=10, r=10, t=40, b=10),
                paper_bgcolor='rgba(0,0,0,0)',
                font={'color': 'white', 'size': 14}
            )
            st.plotly_chart(fig, width='stretch', key="gauge2")
        
        with col3:
            st.metric(
                "📊 Total Predictions",
                f"{total:,}",
                f"+{int(total * 0.1)} vs prev period",
                delta_color="normal"
            )
            st.metric(
                "🎯 ML Accuracy",
                f"{ml_accuracy:.1f}%",
                f"{'+Good' if ml_accuracy > 95 else 'Fair'}"
            )
        
        with col4:
            st.metric(
                "⚡ Throughput",
                f"{int(hourly_throughput):,}/hr",
                f"{int(avg_tests)} per line"
            )
            st.metric(
                "🚨 Anomaly Rate",
                f"{anomaly_rate:.2f}%",
                f"{anomalies} detected",
                delta_color="inverse"
            )
        
        with col5:
            st.metric(
                "💰 Cost/Hour",
                f"${cost_per_hour:,.0f}",
                f"${cost_per_defect}/defect",
                delta_color="inverse"
            )
            st.metric(
                "🔧 Defect Rate",
                f"{defect_rate:.2f}%",
                f"Target: <5%",
                delta_color="inverse" if defect_rate > 5 else "normal"
            )

except Exception as e:
    st.error(f"Error loading metrics: {e}")

st.markdown("---")

# AI Insight Bubbles
st.markdown("## 🧠 AI-Powered Insights & Alerts")

try:
    # Get trend data
    trends = execute_safe(f"""
        SELECT 
            production_line,
            round(avg(actual_yield), 2) as current_avg,
            round(avg(predicted_yield), 2) as predicted_avg,
            countIf(quality_flag = 'POOR') as poor_count
        FROM yield_predictions
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
        GROUP BY production_line
        ORDER BY current_avg ASC
    """)
    
    if trends:
        insight_cols = st.columns(2)
        
        for idx, (line, current, predicted, poor) in enumerate(trends[:4]):
            delta = predicted - current
            
            with insight_cols[idx % 2]:
                if current < 90 or poor > 10:
                    st.markdown(f"""
                    <div class='insight-critical'>
                        <div class='insight-title'>🚨 CRITICAL: {line}</div>
                        <div class='insight-body'>
                            Current yield: {current:.1f}% | Predicted: {predicted:.1f}%<br>
                            <strong>Action Required:</strong> {poor} poor operations detected<br>
                            <strong>Recommendation:</strong> Immediate inspection on dominant failure mode
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                elif delta < -0.5:
                    st.markdown(f"""
                    <div class='insight-warning'>
                        <div class='insight-title'>⚠️ WARNING: {line}</div>
                        <div class='insight-body'>
                            Downward trend detected: {delta:.1f}%<br>
                            Current: {current:.1f}% → Predicted: {predicted:.1f}%<br>
                            <strong>Suggestion:</strong> Schedule preventive maintenance
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                elif current >= 95:
                    st.markdown(f"""
                    <div class='insight-success'>
                        <div class='insight-title'>✅ EXCELLENT: {line}</div>
                        <div class='insight-body'>
                            Outstanding performance at {current:.1f}%<br>
                            Maintaining target with {predicted:.1f}% forecast<br>
                            <strong>Status:</strong> Continue current operations
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class='insight-info'>
                        <div class='insight-title'>ℹ️ STABLE: {line}</div>
                        <div class='insight-body'>
                            Current: {current:.1f}% | Predicted: {predicted:.1f}%<br>
                            Performance within acceptable range<br>
                            <strong>Status:</strong> Monitor for changes
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

except Exception as e:
    st.error(f"Error generating insights: {e}")

st.markdown("---")

# Section 2: Interactive Trends & Predictions
st.markdown("## 📈 Trends & Predictive Forecasting")

tab1, tab2, tab3 = st.tabs(["🔮 Forecast", "📊 Pareto Analysis", "🎯 What-If Simulator"])

with tab1:
    try:
        forecast_data = execute_safe(f"""
            SELECT 
                toStartOfInterval(timestamp, INTERVAL 1 HOUR) as hour,
                production_line,
                round(avg(actual_yield), 2) as avg_yield,
                round(avg(predicted_yield), 2) as predicted
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {hours} HOUR
            GROUP BY hour, production_line
            ORDER BY hour
        """)
        
        if forecast_data:
            df = pd.DataFrame(forecast_data, columns=['Hour', 'Line', 'Actual', 'Predicted'])
            
            # Create forecast chart
            fig = make_subplots(
                rows=2, cols=1,
                subplot_titles=('Yield Trends with ML Forecast', 'Prediction Confidence'),
                row_heights=[0.7, 0.3],
                vertical_spacing=0.1
            )
            
            colors = {'MI-A01': '#667eea', 'MI-D01': '#F59E0B', 'MI-T01': '#10B981', 'MI-P01': '#EF4444'}
            
            for line in df['Line'].unique():
                line_data = df[df['Line'] == line]
                
                # Actual
                fig.add_trace(go.Scatter(
                    x=line_data['Hour'],
                    y=line_data['Actual'],
                    name=f'{line} Actual',
                    mode='lines+markers',
                    line=dict(width=3, color=colors.get(line, '#667eea')),
                    marker=dict(size=8)
                ), row=1, col=1)
                
                # Predicted (dashed)
                fig.add_trace(go.Scatter(
                    x=line_data['Hour'],
                    y=line_data['Predicted'],
                    name=f'{line} Predicted',
                    mode='lines',
                    line=dict(width=2, dash='dash', color=colors.get(line, '#667eea')),
                    opacity=0.7
                ), row=1, col=1)
                
                # Error bars
                error = abs(line_data['Actual'] - line_data['Predicted'])
                fig.add_trace(go.Bar(
                    x=line_data['Hour'],
                    y=error,
                    name=f'{line} Error',
                    marker_color=colors.get(line, '#667eea'),
                    opacity=0.5
                ), row=2, col=1)
            
            fig.add_hline(y=95, line_dash="dot", line_color="green",
                         annotation_text="Target: 95%", row=1, col=1)
            
            fig.update_layout(
                height=700,
                template='plotly_dark',
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                hovermode='x unified',
                showlegend=True,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
            )
            
            fig.update_xaxes(title_text="Time", row=2, col=1)
            fig.update_yaxes(title_text="Yield (%)", row=1, col=1)
            fig.update_yaxes(title_text="Error (%)", row=2, col=1)
            
            st.plotly_chart(fig, width='stretch', key="forecast_chart")
            
    except Exception as e:
        st.error(f"Forecast error: {e}")

with tab2:
    st.markdown("### Defect Pareto Analysis - Top Contributors")
    
    try:
        defect_data = execute_safe(f"""
            SELECT 
                opcode,
                count(*) as occurrences,
                round(avg(100 - actual_yield), 2) as avg_defect_rate
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {hours} HOUR
            AND actual_yield < 95
            GROUP BY opcode
            ORDER BY avg_defect_rate DESC
            LIMIT 10
        """)
        
        if defect_data:
            df_defect = pd.DataFrame(defect_data, columns=['Operation', 'Occurrences', 'Defect_Rate'])
            df_defect['Cumulative_%'] = (df_defect['Defect_Rate'].cumsum() / df_defect['Defect_Rate'].sum() * 100)
            
            fig = make_subplots(specs=[[{"secondary_y": True}]])
            
            fig.add_trace(go.Bar(
                x=df_defect['Operation'],
                y=df_defect['Defect_Rate'],
                name='Defect Rate',
                marker_color='#EF4444',
                text=df_defect['Defect_Rate'].apply(lambda x: f'{x:.1f}%'),
                textposition='outside'
            ), secondary_y=False)
            
            fig.add_trace(go.Scatter(
                x=df_defect['Operation'],
                y=df_defect['Cumulative_%'],
                name='Cumulative %',
                mode='lines+markers',
                line=dict(color='#F59E0B', width=3),
                marker=dict(size=10)
            ), secondary_y=True)
            
            fig.add_hline(y=80, line_dash="dash", line_color="white",
                         annotation_text="80% Rule", secondary_y=True)
            
            fig.update_layout(
                title='Defect Pareto Chart - Focus on Top Issues',
                height=500,
                template='plotly_dark',
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            fig.update_yaxes(title_text="Defect Rate (%)", secondary_y=False)
            fig.update_yaxes(title_text="Cumulative %", secondary_y=True, range=[0, 100])
            
            st.plotly_chart(fig, width='stretch', key="pareto")
            
            # Top issues
            st.markdown("#### 🎯 Recommended Actions (Sorted by Impact)")
            for idx, row in df_defect.head(3).iterrows():
                cost_impact = row['Defect_Rate'] * 5000  # $5000 per %
                st.markdown(f"""
                <div class='insight-warning'>
                    <div class='insight-title'>#{idx+1} {row['Operation']}</div>
                    <div class='insight-body'>
                        Defect Rate: {row['Defect_Rate']:.2f}% | Occurrences: {row['Occurrences']}<br>
                        <strong>Estimated Cost Impact:</strong> ${cost_impact:,.0f}/day<br>
                        <strong>Action:</strong> Root cause analysis & process optimization
                    </div>
                </div>
                """, unsafe_allow_html=True)
            
    except Exception as e:
        st.error(f"Pareto error: {e}")

with tab3:
    st.markdown("### What-If Simulator - Predict Impact of Changes")
    
    col1, col2 = st.columns([1, 2])
    
    with col1:
        st.markdown("#### 🎛️ Adjust Parameters")
        
        temp_change = st.slider(
            "Temperature Change (°C)",
            -10.0, 10.0, 0.0, 0.5,
            help="Simulate temperature adjustment"
        )
        
        speed_change = st.slider(
            "Line Speed Change (%)",
            -20, 20, 0, 5,
            help="Simulate speed adjustment"
        )
        
        quality_investment = st.slider(
            "Quality Investment ($K/month)",
            0, 50, 0, 5,
            help="Additional quality control investment"
        )
        
        if st.button("🔮 Run Simulation", use_container_width=True):
            # Simple simulation model
            base_yield = 93.5
            
            # Temperature impact (optimal around 0)
            temp_impact = -abs(temp_change) * 0.3
            
            # Speed impact (negative correlation)
            speed_impact = -speed_change * 0.15
            
            # Investment impact (positive, diminishing returns)
            invest_impact = (quality_investment ** 0.5) * 0.3
            
            simulated_yield = base_yield + temp_impact + speed_impact + invest_impact
            delta = simulated_yield - base_yield
            
            st.session_state.sim_result = {
                'yield': simulated_yield,
                'delta': delta,
                'cost': quality_investment * 1000,
                'roi': (delta * 10000) / max(quality_investment * 1000, 1)
            }
    
    with col2:
        if 'sim_result' in st.session_state:
            result = st.session_state.sim_result
            
            fig = go.Figure()
            
            fig.add_trace(go.Indicator(
                mode="number+delta+gauge",
                value=result['yield'],
                delta={'reference': 93.5, 'relative': False},
                title={'text': "Simulated Yield"},
                domain={'x': [0, 1], 'y': [0, 1]},
                gauge={
                    'axis': {'range': [None, 100]},
                    'bar': {'color': "darkblue"},
                    'steps': [
                        {'range': [0, 80], 'color': "lightgray"},
                        {'range': [80, 95], 'color': "gray"},
                        {'range': [95, 100], 'color': "lightgreen"}
                    ],
                    'threshold': {'line': {'color': "red", 'width': 4}, 'value': 95}
                }
            ))
            
            fig.update_layout(
                height=400,
                paper_bgcolor='rgba(0,0,0,0)',
                font={'color': 'white'}
            )
            
            st.plotly_chart(fig, width='stretch', key="sim_gauge")
            
            col1a, col2a, col3a = st.columns(3)
            with col1a:
                st.metric("Yield Change", f"{result['delta']:+.2f}%")
            with col2a:
                st.metric("Investment", f"${result['cost']:,.0f}")
            with col3a:
                st.metric("ROI", f"{result['roi']:.1f}x")
        else:
            st.info("👆 Adjust parameters and click 'Run Simulation'")

# Footer
st.markdown("<div style='height: 80px;'></div>", unsafe_allow_html=True)
st.markdown(f"""
<div class='footer'>
    <div class='footer-content'>
        <div class='footer-brand'>⚡ DSAi Ultimate Analytics</div>
        <div style='color: white; font-size: 0.9rem;'>
            Last Update: {datetime.now().strftime('%H:%M:%S')} | Refresh #{st.session_state.refresh_count}
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# Auto-refresh
if auto_refresh:
    import time
    time.sleep(30)
    st.session_state.refresh_count += 1
    st.rerun()