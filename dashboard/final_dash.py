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
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.seasonal import seasonal_decompose
import warnings
warnings.filterwarnings('ignore')

st.set_page_config(
    page_title="AI Yield Analytics | DSAi",
    layout="wide",
    page_icon="🤖",
    initial_sidebar_state="collapsed"
)

# Universal CSS
st.markdown("""
<style>
    .main { background-color: #0E1117; }
    h1 { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; font-weight: 800 !important; font-size: 3rem !important; }
    h2, h3 { color: #FFFFFF !important; font-weight: 700 !important; margin-top: 2rem !important; }
    [data-testid="stMetricValue"] { font-size: 2.5rem !important; font-weight: 800 !important; }
    [data-testid="stMetricLabel"] { font-weight: 600 !important; }
    
    .insight-box { padding: 1.5rem; border-radius: 12px; border-left: 4px solid; margin: 1rem 0; font-weight: 500; }
    .insight-success { background-color: rgba(16, 185, 129, 0.1); border-color: #10B981; }
    .insight-warning { background-color: rgba(245, 158, 11, 0.1); border-color: #F59E0B; }
    .insight-danger { background-color: rgba(239, 68, 68, 0.1); border-color: #EF4444; }
    .insight-info { background-color: rgba(59, 130, 246, 0.1); border-color: #3B82F6; }
    
    .kpi-card { background: linear-gradient(135deg, rgba(102, 126, 234, 0.1) 0%, rgba(118, 75, 162, 0.1) 100%); padding: 1.5rem; border-radius: 12px; border: 2px solid rgba(102, 126, 234, 0.3); text-align: center; }
    .kpi-value { font-size: 2.5rem; font-weight: 800; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .kpi-label { font-size: 0.9rem; font-weight: 600; opacity: 0.8; margin-top: 0.5rem; color: #E5E7EB; }
    
    .footer { position: fixed; bottom: 0; left: 0; right: 0; background: linear-gradient(90deg, rgba(102, 126, 234, 0.95) 0%, rgba(118, 75, 162, 0.95) 100%); padding: 0.8rem 2rem; z-index: 999; }
    .footer-content { display: flex; justify-content: space-between; align-items: center; }
    .footer-brand { font-size: 1.1rem; font-weight: 800; color: white; }
    .footer-info { color: rgba(255, 255, 255, 0.9); font-size: 0.85rem; }
</style>
""", unsafe_allow_html=True)

# Header
col1, col2 = st.columns([4, 1])
with col1:
    st.markdown("# 🤖 AI-Powered Yield Analytics")
    st.markdown("### Advanced Time-Series Forecasting & Predictive Intelligence")
with col2:
    st.markdown("""
    <div style='text-align: right; padding-top: 1rem;'>
        <div style='font-size: 1.5rem; font-weight: 800; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent;'>
            Powered by DSAi
        </div>
    </div>
    """, unsafe_allow_html=True)

# Session state for caching
if 'last_refresh' not in st.session_state:
    st.session_state.last_refresh = datetime.now()
    st.session_state.cached_data = {}

# Controls
col1, col2, col3 = st.columns([1, 2, 1])
with col1:
    if st.button("🔄 Refresh", use_container_width=True):
        st.session_state.cached_data = {}
        st.session_state.last_refresh = datetime.now()
        st.rerun()

with col2:
    time_range = st.selectbox(
        "📅 Analysis Period",
        ["Last Hour", "Last 6 Hours", "Last 24 Hours", "Last 7 Days", "Last 30 Days"],
        index=2,
        key="time_range_selector"
    )

with col3:
    forecast_horizon = st.selectbox("🔮 Forecast", ["1 Hour", "4 Hours", "24 Hours"], index=1)

interval_map = {"Last Hour": 1, "Last 6 Hours": 6, "Last 24 Hours": 24, "Last 7 Days": 168, "Last 30 Days": 720}
forecast_map = {"1 Hour": 1, "4 Hours": 4, "24 Hours": 24}
hours = interval_map[time_range]
forecast_hours = forecast_map[forecast_horizon]

st.markdown("---")

# Cache key for current selection
cache_key = f"{time_range}_{forecast_horizon}"

# Executive Summary
st.markdown("## 📊 Executive Summary")

col1, col2, col3, col4, col5 = st.columns(5)

try:
    summary = execute_query(f"""
        SELECT 
            count(*) as total_preds,
            round(avg(actual_yield), 2) as avg_yield,
            round(avg(abs(actual_yield - predicted_yield)), 2) as avg_error,
            countIf(actual_yield >= 95) as excellent_count,
            countIf(actual_yield < 80) as poor_count
        FROM yield_predictions
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
    """)
    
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
        st.markdown("### 🧠 AI-Powered Insights")
        
        insights_col1, insights_col2 = st.columns(2)
        
        with insights_col1:
            if avg_yield >= 95:
                st.markdown(f"""
                <div class='insight-box insight-success'>
                    <strong>✅ EXCELLENT PERFORMANCE</strong><br>
                    Average yield of {avg_yield:.1f}% exceeds target. {excellence_rate:.0f}% of operations are performing excellently.
                </div>
                """, unsafe_allow_html=True)
            elif avg_yield >= 90:
                st.markdown(f"""
                <div class='insight-box insight-warning'>
                    <strong>⚠️ GOOD BUT CAN IMPROVE</strong><br>
                    Average yield of {avg_yield:.1f}% is good but below excellence threshold.
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class='insight-box insight-danger'>
                    <strong>🚨 ACTION REQUIRED</strong><br>
                    Average yield of {avg_yield:.1f}% is below target.
                </div>
                """, unsafe_allow_html=True)
        
        with insights_col2:
            if avg_error < 0.5:
                st.markdown(f"""
                <div class='insight-box insight-success'>
                    <strong>🎯 HIGHLY ACCURATE PREDICTIONS</strong><br>
                    ML model error is only {avg_error:.2f}%, demonstrating {accuracy:.1f}% accuracy.
                </div>
                """, unsafe_allow_html=True)
            elif avg_error < 1.0:
                st.markdown(f"""
                <div class='insight-box insight-info'>
                    <strong>📊 GOOD PREDICTION QUALITY</strong><br>
                    ML model error of {avg_error:.2f}% is acceptable.
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class='insight-box insight-warning'>
                    <strong>⚡ MODEL RECALIBRATION SUGGESTED</strong><br>
                    Error of {avg_error:.2f}% indicates model needs retraining.
                </div>
                """, unsafe_allow_html=True)
        
except Exception as e:
    st.error(f"Error loading summary: {e}")

st.markdown("---")

# Advanced Time-Series Analysis
st.markdown("## 📈 Advanced Time-Series Forecasting (ARIMA/SARIMA)")

tab1, tab2, tab3, tab4 = st.tabs([
    "🔮 ARIMA Forecast",
    "📊 Seasonal Decomposition", 
    "📉 Trend Analysis",
    "🎯 Anomaly Detection"
])

with tab1:
    st.markdown(f"### ARIMA Forecast - Next {forecast_horizon}")
    
    try:
        # Get time-series data
        ts_data = execute_query(f"""
            SELECT 
                toStartOfInterval(timestamp, INTERVAL 1 HOUR) as hour,
                production_line,
                round(avg(actual_yield), 2) as avg_yield
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {min(hours, 168)} HOUR
            GROUP BY hour, production_line
            ORDER BY hour
        """)
        
        if ts_data and len(ts_data) > 20:
            df_ts = pd.DataFrame(ts_data, columns=['Hour', 'Line', 'Yield'])
            
            # Create forecast for each line
            forecasts = {}
            
            for line in df_ts['Line'].unique():
                line_data = df_ts[df_ts['Line'] == line].set_index('Hour')['Yield']
                
                if len(line_data) >= 10:
                    try:
                        # Fit ARIMA model
                        model = ARIMA(line_data, order=(2, 1, 2))
                        fitted = model.fit()
                        
                        # Forecast
                        forecast = fitted.forecast(steps=forecast_hours)
                        forecasts[line] = forecast
                        
                    except:
                        forecasts[line] = None
            
            # Plot
            fig = go.Figure()
            
            for line in df_ts['Line'].unique():
                line_data = df_ts[df_ts['Line'] == line]
                
                # Historical data
                fig.add_trace(go.Scatter(
                    x=line_data['Hour'],
                    y=line_data['Yield'],
                    name=f'{line} (Historical)',
                    mode='lines+markers',
                    line=dict(width=2)
                ))
                
                # Forecast
                if line in forecasts and forecasts[line] is not None:
                    last_time = line_data['Hour'].max()
                    forecast_times = pd.date_range(
                        start=last_time + pd.Timedelta(hours=1),
                        periods=forecast_hours,
                        freq='H'
                    )
                    
                    fig.add_trace(go.Scatter(
                        x=forecast_times,
                        y=forecasts[line],
                        name=f'{line} (Forecast)',
                        mode='lines+markers',
                        line=dict(width=2, dash='dash'),
                        marker=dict(symbol='diamond', size=10)
                    ))
            
            fig.add_hline(y=95, line_dash="dot", line_color="green",
                         annotation_text="Target: 95%")
            
            fig.update_layout(
                title=f"ARIMA Forecast - Next {forecast_hours} Hours",
                xaxis_title="Time",
                yaxis_title="Yield (%)",
                height=600,
                hovermode='x unified',
                template='plotly_dark',
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            st.plotly_chart(fig, width='stretch')
            
            # Show forecast values
            st.markdown("#### 📊 Forecasted Values")
            forecast_data = []
            for line, forecast in forecasts.items():
                if forecast is not None:
                    forecast_data.append({
                        'Line': line,
                        'Current': df_ts[df_ts['Line'] == line]['Yield'].iloc[-1],
                        f'+1hr': forecast[0] if len(forecast) > 0 else None,
                        f'+{forecast_hours//2}hr': forecast[forecast_hours//2] if len(forecast) > forecast_hours//2 else None,
                        f'+{forecast_hours}hr': forecast[-1] if len(forecast) > 0 else None,
                        'Trend': '📈' if forecast[-1] > forecast[0] else '📉' if forecast[-1] < forecast[0] else '➡️'
                    })
            
            if forecast_data:
                df_forecast = pd.DataFrame(forecast_data)
                
                # Color code based on values
                def color_forecast(val):
                    try:
                        if val >= 95:
                            return 'background-color: #D1FAE5; color: #065F46'
                        elif val >= 90:
                            return 'background-color: #FEF3C7; color: #92400E'
                        else:
                            return 'background-color: #FEE2E2; color: #991B1B'
                    except:
                        return ''
                
                styled = df_forecast.style.map(color_forecast, subset=[col for col in df_forecast.columns if 'hr' in col or col == 'Current'])
                st.dataframe(styled, width='stretch')
                
        else:
            st.info("⏳ Not enough data for ARIMA forecasting. Need at least 20 data points.")
            
    except Exception as e:
        st.error(f"Forecast error: {e}")

with tab2:
    st.markdown("### Seasonal Decomposition Analysis")
    
    try:
        ts_data = execute_query(f"""
            SELECT 
                toStartOfInterval(timestamp, INTERVAL 1 HOUR) as hour,
                production_line,
                round(avg(actual_yield), 2) as avg_yield
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {min(hours, 168)} HOUR
            GROUP BY hour, production_line
            ORDER BY hour
        """)
        
        if ts_data and len(ts_data) > 48:
            df_ts = pd.DataFrame(ts_data, columns=['Hour', 'Line', 'Yield'])
            
            line_selected = st.selectbox("Select Production Line", df_ts['Line'].unique())
            
            line_data = df_ts[df_ts['Line'] == line_selected].set_index('Hour')['Yield']
            
            if len(line_data) >= 24:
                # Decomposition
                decomposition = seasonal_decompose(line_data, model='additive', period=min(24, len(line_data)//2))
                
                # Plot
                fig = make_subplots(
                    rows=4, cols=1,
                    subplot_titles=('Original', 'Trend', 'Seasonal', 'Residual'),
                    vertical_spacing=0.08
                )
                
                fig.add_trace(go.Scatter(x=line_data.index, y=line_data, name='Original', line=dict(color='#667eea')), row=1, col=1)
                fig.add_trace(go.Scatter(x=decomposition.trend.index, y=decomposition.trend, name='Trend', line=dict(color='#10B981')), row=2, col=1)
                fig.add_trace(go.Scatter(x=decomposition.seasonal.index, y=decomposition.seasonal, name='Seasonal', line=dict(color='#F59E0B')), row=3, col=1)
                fig.add_trace(go.Scatter(x=decomposition.resid.index, y=decomposition.resid, name='Residual', line=dict(color='#EF4444')), row=4, col=1)
                
                fig.update_layout(
                    height=800,
                    showlegend=False,
                    template='plotly_dark',
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )
                
                st.plotly_chart(fig, width='stretch')
                
                # Insights
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    trend_direction = "upward" if decomposition.trend.iloc[-1] > decomposition.trend.iloc[0] else "downward"
                    trend_change = abs(decomposition.trend.iloc[-1] - decomposition.trend.iloc[0])
                    st.markdown(f"""
                    <div class='insight-box insight-info'>
                        <strong>📈 Trend</strong><br>
                        {trend_direction.capitalize()} trend detected<br>
                        Change: {trend_change:.2f}%
                    </div>
                    """, unsafe_allow_html=True)
                
                with col2:
                    seasonality_strength = decomposition.seasonal.std()
                    st.markdown(f"""
                    <div class='insight-box insight-info'>
                        <strong>🔄 Seasonality</strong><br>
                        Pattern strength: {seasonality_strength:.2f}<br>
                        Period: {24} hours
                    </div>
                    """, unsafe_allow_html=True)
                
                with col3:
                    noise_level = decomposition.resid.std()
                    st.markdown(f"""
                    <div class='insight-box insight-info'>
                        <strong>📊 Noise</strong><br>
                        Noise level: {noise_level:.2f}<br>
                        {"Low variance" if noise_level < 2 else "High variance"}
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.info("Need at least 24 hours of data for seasonal decomposition")
                
    except Exception as e:
        st.error(f"Decomposition error: {e}")

with tab3:
    st.markdown("### Long-Term Trend Analysis")
    
    try:
        trend_data = execute_query("""
            SELECT 
                toDate(timestamp) as date,
                production_line,
                round(avg(actual_yield), 2) as avg_yield,
                count(*) as predictions
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL 30 DAY
            GROUP BY date, production_line
            ORDER BY date
        """)
        
        if trend_data:
            df_trend = pd.DataFrame(trend_data, columns=['Date', 'Line', 'Avg_Yield', 'Predictions'])
            
            fig = px.line(
                df_trend,
                x='Date',
                y='Avg_Yield',
                color='Line',
                title='30-Day Yield Trend with Moving Average',
                markers=True
            )
            
            # Add moving average
            for line in df_trend['Line'].unique():
                line_data = df_trend[df_trend['Line'] == line].copy()
                line_data['MA7'] = line_data['Avg_Yield'].rolling(window=7, min_periods=1).mean()
                
                fig.add_trace(go.Scatter(
                    x=line_data['Date'],
                    y=line_data['MA7'],
                    name=f'{line} (7-day MA)',
                    line=dict(dash='dash', width=2),
                    opacity=0.7
                ))
            
            fig.add_hline(y=95, line_dash="dot", line_color="green")
            
            fig.update_layout(
                height=600,
                template='plotly_dark',
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            st.plotly_chart(fig, width='stretch')
            
            # Trend insights
            st.markdown("#### 📊 Trend Insights")
            
            for line in df_trend['Line'].unique():
                line_data = df_trend[df_trend['Line'] == line]
                if len(line_data) >= 7:
                    recent_avg = line_data.tail(7)['Avg_Yield'].mean()
                    prev_avg = line_data.head(7)['Avg_Yield'].mean()
                    change = recent_avg - prev_avg
                    
                    icon = "📈" if change > 0 else "📉" if change < 0 else "➡️"
                    color_class = "success" if change > 0 else "warning" if change < -1 else "info"
                    
                    st.markdown(f"""
                    <div class='insight-box insight-{color_class}'>
                        <strong>{icon} {line}</strong><br>
                        Recent average: {recent_avg:.2f}% | Change: {change:+.2f}%<br>
                        {"Improving trend" if change > 0 else "Declining trend" if change < 0 else "Stable"}
                    </div>
                    """, unsafe_allow_html=True)
            
    except Exception as e:
        st.error(f"Trend analysis error: {e}")

with tab4:
    st.markdown("### Anomaly Detection")
    
    try:
        anomaly_data = execute_query(f"""
            SELECT 
                timestamp,
                production_line,
                actual_yield,
                predicted_yield,
                abs(actual_yield - predicted_yield) as error,
                quality_flag
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {hours} HOUR
            ORDER BY timestamp
        """)
        
        if anomaly_data:
            df_anomaly = pd.DataFrame(anomaly_data, columns=[
                'Time', 'Line', 'Actual', 'Predicted', 'Error', 'Quality'
            ])
            
            # Detect anomalies (error > 3 std deviations)
            threshold = df_anomaly['Error'].std() * 3
            df_anomaly['Anomaly'] = df_anomaly['Error'] > threshold
            
            # Plot
            fig = go.Figure()
            
            for line in df_anomaly['Line'].unique():
                line_data = df_anomaly[df_anomaly['Line'] == line]
                
                # Normal points
                normal = line_data[~line_data['Anomaly']]
                fig.add_trace(go.Scatter(
                    x=normal['Time'],
                    y=normal['Actual'],
                    name=f'{line}',
                    mode='markers',
                    marker=dict(size=6)
                ))
                
                # Anomalies
                anomalies = line_data[line_data['Anomaly']]
                if len(anomalies) > 0:
                    fig.add_trace(go.Scatter(
                        x=anomalies['Time'],
                        y=anomalies['Actual'],
                        name=f'{line} (Anomaly)',
                        mode='markers',
                        marker=dict(size=15, symbol='x', color='red', line=dict(width=2))
                    ))
            
            fig.update_layout(
                title='Anomaly Detection (3σ threshold)',
                xaxis_title='Time',
                yaxis_title='Yield (%)',
                height=600,
                template='plotly_dark',
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)'
            )
            
            st.plotly_chart(fig, width='stretch')
            
            # Anomaly summary
            total_anomalies = df_anomaly['Anomaly'].sum()
            anomaly_rate = (total_anomalies / len(df_anomaly) * 100)
            
            col1, col2, col3 = st.columns(3)
            
            with col1:
                st.markdown(f"""
                <div class='kpi-card'>
                    <div class='kpi-value'>{total_anomalies}</div>
                    <div class='kpi-label'>Anomalies Detected</div>
                </div>
                """, unsafe_allow_html=True)
            
            with col2:
                st.markdown(f"""
                <div class='kpi-card'>
                    <div class='kpi-value'>{anomaly_rate:.2f}%</div>
                    <div class='kpi-label'>Anomaly Rate</div>
                </div>
                """, unsafe_allow_html=True)
            
            with col3:
                st.markdown(f"""
                <div class='kpi-card'>
                    <div class='kpi-value'>{threshold:.2f}%</div>
                    <div class='kpi-label'>Detection Threshold</div>
                </div>
                """, unsafe_allow_html=True)
            
            # List anomalies
            if total_anomalies > 0:
                st.markdown("#### 🚨 Recent Anomalies")
                anomaly_list = df_anomaly[df_anomaly['Anomaly']].sort_values('Time', ascending=False).head(10)
                st.dataframe(anomaly_list[['Time', 'Line', 'Actual', 'Predicted', 'Error', 'Quality']], width='stretch')
            
    except Exception as e:
        st.error(f"Anomaly detection error: {e}")

# Footer
st.markdown("<div style='height: 80px;'></div>", unsafe_allow_html=True)
st.markdown(f"""
<div class='footer'>
    <div class='footer-content'>
        <div class='footer-brand'>⚡ Powered by DSAi</div>
        <div class='footer-info'>Real-Time AI Analytics | ARIMA/SARIMA Forecasting | Last Update: {st.session_state.last_refresh.strftime('%H:%M:%S')} | Auto-refresh: 30s</div>
    </div>
</div>
""", unsafe_allow_html=True)

# Auto-refresh
import time as time_module
time_module.sleep(30)
st.rerun()