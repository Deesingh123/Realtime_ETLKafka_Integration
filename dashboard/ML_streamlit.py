import streamlit as st
import pandas as pd
import sys
import os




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
import time

st.set_page_config(
    page_title="AI Yield Analytics | DSAi",
    layout="wide",
    page_icon="🤖",
    initial_sidebar_state="collapsed"
)

# Dark Mode CSS
st.markdown("""
<style>
    .main { background-color: #0E1117; }
    h1, h2, h3 { color: #FFFFFF !important; font-weight: 700 !important; }
    h1 { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    
    .stMetric {
        background: linear-gradient(135deg, #1a1d29 0%, #2d3748 100%);
        padding: 20px;
        border-radius: 12px;
        border: 1px solid #374151;
    }
    
    .stMetric label { color: #9CA3AF !important; font-weight: 600 !important; }
    .stMetric [data-testid="stMetricValue"] { color: #FFFFFF !important; font-size: 32px !important; }
    
    .stButton button {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        border-radius: 8px;
        padding: 10px 24px;
        font-weight: 600;
    }
    
    .footer {
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        background: linear-gradient(90deg, #1a1d29 0%, #2d3748 100%);
        padding: 12px 24px;
        border-top: 2px solid #667eea;
        z-index: 999;
    }
    
    .footer-brand {
        font-size: 16px;
        font-weight: 700;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
</style>
""", unsafe_allow_html=True)

# Header
col_title, col_brand = st.columns([3, 1])
with col_title:
    st.markdown("# 🤖 AI-Powered Yield Analytics")
    st.markdown("### Time-Series Predictive Intelligence")
with col_brand:
    st.markdown("""
    <div style='text-align: right; padding-top: 20px;'>
        <div style='font-size: 24px; font-weight: 700; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent;'>
            Powered by DSAi
        </div>
    </div>
    """, unsafe_allow_html=True)

# Controls
col_refresh, col_date = st.columns([1, 3])
with col_refresh:
    if st.button("🔄 Refresh Data", use_container_width=True):
        st.rerun()

with col_date:
    time_range = st.selectbox(
        "📅 Analysis Period",
        ["Last Hour", "Last 6 Hours", "Last 24 Hours", "Last 7 Days", "Last 30 Days"],
        index=2
    )

interval_map = {
    "Last Hour": 1,
    "Last 6 Hours": 6,
    "Last 24 Hours": 24,
    "Last 7 Days": 168,
    "Last 30 Days": 720
}
hours = interval_map[time_range]

st.markdown("---")

# Prediction Statistics Summary
st.markdown("### 📊 Prediction History Overview")

col1, col2, col3, col4 = st.columns(4)

try:
    summary = execute_query("""
        SELECT 
            count(*) as total,
            min(timestamp) as oldest,
            max(timestamp) as newest,
            round(avg(abs(actual_yield - predicted_yield)), 2) as avg_error,
            countIf(abs(actual_yield - predicted_yield) < 1) as accurate
        FROM yield_predictions
    """)
    
    if summary and summary[0][0] > 0:
        total, oldest, newest, avg_error, accurate = summary[0]
        accuracy = (accurate / total * 100) if total > 0 else 0
        
        # Calculate time span
        if oldest and newest:
            time_span = newest - oldest
            days = time_span.days
            hours_span = (time_span.seconds // 3600)
        else:
            days = 0
            hours_span = 0
        
        with col1:
            st.metric("📈 Total Predictions", f"{total:,}")
            st.caption(f"Since {oldest.strftime('%Y-%m-%d') if oldest else 'N/A'}")
        
        with col2:
            st.metric("⏱️ Time Span", f"{days}d {hours_span}h")
            st.caption(f"Latest: {newest.strftime('%H:%M') if newest else 'N/A'}")
        
        with col3:
            st.metric("🎯 Accuracy", f"{accuracy:.1f}%")
            st.caption(f"Within ±1% error")
        
        with col4:
            st.metric("📉 Avg Error", f"{avg_error:.2f}%")
            st.caption(f"Mean absolute error")
            
except Exception as e:
    st.error(f"Error loading summary: {e}")

st.markdown("---")

# Production Lines Current Status
st.markdown("### 🏭 Current Production Line Performance")

try:
    current_perf = execute_query(f"""
        SELECT 
            production_line,
            round(avg(actual_yield), 2) as avg_actual,
            round(avg(predicted_yield), 2) as avg_predicted,
            count(*) as predictions
        FROM yield_predictions
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
        GROUP BY production_line
        ORDER BY avg_actual DESC
    """)
    
    if current_perf:
        cols = st.columns(len(current_perf))
        for idx, (line, actual, predicted, count) in enumerate(current_perf):
            with cols[idx]:
                delta = predicted - actual
                status = "🟢" if actual >= 95 else "🟡" if actual >= 90 else "🟠"
                st.metric(
                    f"{status} {line}",
                    f"{actual:.1f}%",
                    f"{delta:+.1f}% pred"
                )
                st.caption(f"{count:,} predictions")
                
except Exception as e:
    st.error(f"Error: {e}")

st.markdown("---")

# Time-Series Visualizations
st.markdown("### 📈 Time-Series Analysis")

tab1, tab2, tab3, tab4 = st.tabs([
    "🎯 Prediction Trends",
    "📊 Error Analysis",
    "🔥 Performance Heatmap",
    "📉 Historical Comparison"
])

with tab1:
    st.markdown("#### Yield Predictions Over Time")
    
    try:
        trends = execute_query(f"""
            SELECT 
                toStartOfInterval(timestamp, INTERVAL 1 HOUR) as hour,
                production_line,
                round(avg(actual_yield), 2) as avg_actual,
                round(avg(predicted_yield), 2) as avg_predicted,
                count(*) as predictions
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {hours} HOUR
            GROUP BY hour, production_line
            ORDER BY hour, production_line
        """)
        
        if trends:
            df_trends = pd.DataFrame(trends, columns=[
                'Hour', 'Line', 'Actual', 'Predicted', 'Count'
            ])
            
            # Create subplot
            fig = make_subplots(
                rows=2, cols=1,
                subplot_titles=('Yield Trends', 'Prediction Volume'),
                row_heights=[0.7, 0.3],
                vertical_spacing=0.1
            )
            
            # Yield trends
            for line in df_trends['Line'].unique():
                line_data = df_trends[df_trends['Line'] == line]
                
                # Actual
                fig.add_trace(
                    go.Scatter(
                        x=line_data['Hour'],
                        y=line_data['Actual'],
                        name=f'{line} Actual',
                        mode='lines+markers',
                        line=dict(width=3)
                    ),
                    row=1, col=1
                )
                
                # Predicted
                fig.add_trace(
                    go.Scatter(
                        x=line_data['Hour'],
                        y=line_data['Predicted'],
                        name=f'{line} Predicted',
                        mode='lines',
                        line=dict(dash='dash', width=2)
                    ),
                    row=1, col=1
                )
                
                # Prediction count
                fig.add_trace(
                    go.Bar(
                        x=line_data['Hour'],
                        y=line_data['Count'],
                        name=f'{line} Count',
                        showlegend=False
                    ),
                    row=2, col=1
                )
            
            fig.update_xaxes(title_text="Time", row=2, col=1)
            fig.update_yaxes(title_text="Yield (%)", row=1, col=1)
            fig.update_yaxes(title_text="Predictions", row=2, col=1)
            
            fig.update_layout(
                height=700,
                paper_bgcolor='#1F2937',
                plot_bgcolor='#1F2937',
                font=dict(color='#E5E7EB'),
                xaxis=dict(gridcolor='#374151'),
                yaxis=dict(gridcolor='#374151')
            )
            
            st.plotly_chart(fig, width='stretch')
            
    except Exception as e:
        st.error(f"Trend error: {e}")

with tab2:
    st.markdown("#### Prediction Error Analysis Over Time")
    
    col1, col2 = st.columns(2)
    
    with col1:
        try:
            error_trend = execute_query(f"""
                SELECT 
                    toStartOfInterval(timestamp, INTERVAL 1 HOUR) as hour,
                    production_line,
                    round(avg(abs(actual_yield - predicted_yield)), 2) as avg_error,
                    max(abs(actual_yield - predicted_yield)) as max_error
                FROM yield_predictions
                WHERE timestamp >= now() - INTERVAL {hours} HOUR
                GROUP BY hour, production_line
                ORDER BY hour
            """)
            
            if error_trend:
                df_error = pd.DataFrame(error_trend, columns=[
                    'Hour', 'Line', 'Avg_Error', 'Max_Error'
                ])
                
                fig = px.line(
                    df_error,
                    x='Hour',
                    y='Avg_Error',
                    color='Line',
                    title='Average Error Trend',
                    template='plotly_dark'
                )
                
                fig.add_hline(y=1, line_dash="dash", line_color="red",
                             annotation_text="±1% threshold")
                
                fig.update_layout(
                    height=400,
                    paper_bgcolor='#1F2937',
                    font=dict(color='#E5E7EB')
                )
                
                st.plotly_chart(fig, width='stretch')
                
        except Exception as e:
            st.error(f"Error trend: {e}")
    
    with col2:
        try:
            error_dist = execute_query(f"""
                SELECT 
                    actual_yield - predicted_yield as error,
                    production_line
                FROM yield_predictions
                WHERE timestamp >= now() - INTERVAL {hours} HOUR
            """)
            
            if error_dist:
                df_dist = pd.DataFrame(error_dist, columns=['Error', 'Line'])
                
                fig = px.histogram(
                    df_dist,
                    x='Error',
                    color='Line',
                    nbins=50,
                    title='Error Distribution',
                    template='plotly_dark'
                )
                
                fig.add_vline(x=0, line_dash="dash", line_color="green")
                
                fig.update_layout(
                    height=400,
                    paper_bgcolor='#1F2937',
                    font=dict(color='#E5E7EB')
                )
                
                st.plotly_chart(fig, width='stretch')
                
        except Exception as e:
            st.error(f"Distribution error: {e}")

with tab3:
    st.markdown("#### Daily Performance Heatmap")
    
    try:
        heatmap = execute_query(f"""
            SELECT 
                production_line,
                toHour(timestamp) as hour,
                round(avg(actual_yield), 2) as avg_yield,
                count(*) as predictions
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {min(hours, 168)} HOUR
            GROUP BY production_line, hour
            ORDER BY production_line, hour
        """)
        
        if heatmap:
            df_heat = pd.DataFrame(heatmap, columns=['Line', 'Hour', 'Yield', 'Count'])
            
            pivot = df_heat.pivot(index='Line', columns='Hour', values='Yield')
            
            fig = px.imshow(
                pivot,
                labels=dict(x="Hour of Day", y="Line", color="Yield (%)"),
                color_continuous_scale='RdYlGn',
                aspect="auto"
            )
            
            fig.update_layout(
                height=400,
                paper_bgcolor='#1F2937',
                font=dict(color='#E5E7EB')
            )
            
            st.plotly_chart(fig, width='stretch')
            
    except Exception as e:
        st.error(f"Heatmap error: {e}")

with tab4:
    st.markdown("#### Historical Performance Comparison")
    
    try:
        comparison = execute_query("""
            SELECT 
                toDate(timestamp) as date,
                production_line,
                round(avg(actual_yield), 2) as avg_yield,
                count(*) as predictions
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL 30 DAY
            GROUP BY date, production_line
            ORDER BY date, production_line
        """)
        
        if comparison:
            df_comp = pd.DataFrame(comparison, columns=[
                'Date', 'Line', 'Avg_Yield', 'Predictions'
            ])
            
            fig = px.line(
                df_comp,
                x='Date',
                y='Avg_Yield',
                color='Line',
                title='30-Day Yield Trend',
                markers=True,
                template='plotly_dark'
            )
            
            fig.add_hline(y=95, line_dash="dash", line_color="green",
                         annotation_text="Target: 95%")
            
            fig.update_layout(
                height=500,
                paper_bgcolor='#1F2937',
                font=dict(color='#E5E7EB')
            )
            
            st.plotly_chart(fig, width='stretch')
            
    except Exception as e:
        st.error(f"Comparison error: {e}")

st.markdown("---")

# Recent Predictions Table
st.markdown("### 🔮 Recent Predictions")

try:
    recent = execute_query("""
        SELECT 
            timestamp,
            production_line,
            opcode,
            round(actual_yield, 1) as actual,
            round(predicted_yield, 1) as predicted,
            round(abs(actual_yield - predicted_yield), 2) as error,
            quality_flag
        FROM yield_predictions
        ORDER BY timestamp DESC
        LIMIT 100
    """)
    
    if recent:
        df_recent = pd.DataFrame(recent, columns=[
            'Time', 'Line', 'Operation', 'Actual %', 'Predicted %', 'Error %', 'Status'
        ])
        
        st.dataframe(df_recent, width='stretch', height=400)
        
except Exception as e:
    st.error(f"Table error: {e}")

# Footer
st.markdown("""
<div class='footer'>
    <div class='footer-brand'>⚡ Powered by DSAi</div>
    <div style='color: #9CA3AF; font-size: 12px;'>
        Real-Time AI Analytics | © 2025
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown("<div style='height: 60px;'></div>", unsafe_allow_html=True)