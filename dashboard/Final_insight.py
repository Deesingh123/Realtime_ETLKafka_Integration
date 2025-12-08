import streamlit as st
import pandas as pd
import sys
import os
sys.path.append('C:/YIELD-REALTIME-PRO/ml')
from clickhouse_manager import execute_query
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import numpy as np

st.set_page_config(
    page_title="AI Yield Analytics | DSAi",
    layout="wide",
    page_icon="🤖",
    initial_sidebar_state="collapsed"
)

# Universal CSS that works in both light and dark themes
st.markdown("""
<style>
    /* Responsive to theme */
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
    
    /* Headers */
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
    
    /* Metric cards */
    [data-testid="stMetricValue"] {
        font-size: 2.5rem !important;
        font-weight: 800 !important;
    }
    
    [data-testid="stMetricLabel"] {
        font-weight: 600 !important;
        font-size: 1rem !important;
    }
    
    /* Insight boxes */
    .insight-box {
        padding: 1.5rem;
        border-radius: 12px;
        border-left: 4px solid;
        margin: 1rem 0;
        font-weight: 500;
    }
    
    .insight-success {
        background-color: rgba(16, 185, 129, 0.1);
        border-color: #10B981;
    }
    
    .insight-warning {
        background-color: rgba(245, 158, 11, 0.1);
        border-color: #F59E0B;
    }
    
    .insight-danger {
        background-color: rgba(239, 68, 68, 0.1);
        border-color: #EF4444;
    }
    
    .insight-info {
        background-color: rgba(59, 130, 246, 0.1);
        border-color: #3B82F6;
    }
    
    /* KPI Cards */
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
    
    /* Status badges */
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
    
    /* Footer */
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

# Controls
col1, col2, col3 = st.columns([1, 2, 1])
with col1:
    if st.button("🔄 Refresh", use_container_width=True):
        st.rerun()
with col2:
    time_range = st.selectbox(
        "📅 Analysis Period",
        ["Last Hour", "Last 6 Hours", "Last 24 Hours", "Last 7 Days", "Last 30 Days"],
        index=2
    )
with col3:
    view_mode = st.selectbox("📊 View", ["Overview", "Deep Dive"])

interval_map = {
    "Last Hour": 1, "Last 6 Hours": 6, "Last 24 Hours": 24,
    "Last 7 Days": 168, "Last 30 Days": 720
}
hours = interval_map[time_range]

st.markdown("---")

# Executive Summary Section
st.markdown("## 📊 Executive Summary")

col1, col2, col3, col4, col5 = st.columns(5)

try:
    # Overall metrics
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
            color = "success" if avg_yield >= 95 else "warning" if avg_yield >= 90 else "danger"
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
                    Average yield of {avg_yield:.1f}% exceeds target (95%). 
                    {excellence_rate:.0f}% of operations are performing excellently.
                </div>
                """, unsafe_allow_html=True)
            elif avg_yield >= 90:
                st.markdown(f"""
                <div class='insight-box insight-warning'>
                    <strong>⚠️ GOOD BUT CAN IMPROVE</strong><br>
                    Average yield of {avg_yield:.1f}% is good but below excellence threshold. 
                    Focus on improving {100-excellence_rate:.0f}% of operations.
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class='insight-box insight-danger'>
                    <strong>🚨 ACTION REQUIRED</strong><br>
                    Average yield of {avg_yield:.1f}% is below target. 
                    Immediate attention needed on {100-excellence_rate:.0f}% of operations.
                </div>
                """, unsafe_allow_html=True)
        
        with insights_col2:
            if avg_error < 0.5:
                st.markdown(f"""
                <div class='insight-box insight-success'>
                    <strong>🎯 HIGHLY ACCURATE PREDICTIONS</strong><br>
                    ML model error is only {avg_error:.2f}%, demonstrating {accuracy:.1f}% accuracy.
                    Predictions are highly reliable for decision-making.
                </div>
                """, unsafe_allow_html=True)
            elif avg_error < 1.0:
                st.markdown(f"""
                <div class='insight-box insight-info'>
                    <strong>📊 GOOD PREDICTION QUALITY</strong><br>
                    ML model error of {avg_error:.2f}% is acceptable. 
                    Model provides {accuracy:.1f}% accurate forecasts.
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class='insight-box insight-warning'>
                    <strong>⚡ MODEL RECALIBRATION SUGGESTED</strong><br>
                    Error of {avg_error:.2f}% indicates model needs retraining.
                    Consider updating with recent production patterns.
                </div>
                """, unsafe_allow_html=True)
        
except Exception as e:
    st.error(f"Error loading summary: {e}")

st.markdown("---")

# Production Line Performance
st.markdown("## 🏭 Production Line Performance")

try:
    line_perf = execute_query(f"""
        SELECT 
            production_line,
            count(*) as total_ops,
            round(avg(actual_yield), 2) as avg_yield,
            round(avg(predicted_yield), 2) as avg_pred,
            round(min(actual_yield), 2) as min_yield,
            round(max(actual_yield), 2) as max_yield,
            round(stddevPop(actual_yield), 2) as std_dev,
            countIf(actual_yield >= 95) as excellent,
            countIf(actual_yield < 80) as poor
        FROM yield_predictions
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
        GROUP BY production_line
        ORDER BY avg_yield DESC
    """)
    
    if line_perf:
        for line, ops, avg, pred, min_y, max_y, std, exc, poor in line_perf:
            
            # Determine status
            if avg >= 95:
                badge_class = "badge-excellent"
                status = "EXCELLENT"
                icon = "🟢"
            elif avg >= 90:
                badge_class = "badge-good"
                status = "GOOD"
                icon = "🟡"
            else:
                badge_class = "badge-warning"
                status = "NEEDS ATTENTION"
                icon = "🔴"
            
            excellence_pct = (exc / ops * 100) if ops > 0 else 0
            variability = "Low" if std < 2 else "Medium" if std < 4 else "High"
            
            with st.expander(f"{icon} **{line}** - {avg:.1f}% ({status})", expanded=True):
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("Average Yield", f"{avg:.1f}%", f"{pred - avg:+.1f}% predicted")
                
                with col2:
                    st.metric("Operations", f"{ops:,}", f"{excellence_pct:.0f}% excellent")
                
                with col3:
                    st.metric("Range", f"{min_y:.1f}% - {max_y:.1f}%", f"σ={std:.2f}")
                
                with col4:
                    st.metric("Variability", variability, f"{poor} poor ops")
                
                # Mini insight
                if excellence_pct >= 80:
                    st.markdown(f"<div class='insight-box insight-success'>✅ {line} is performing excellently with {excellence_pct:.0f}% excellent operations.</div>", unsafe_allow_html=True)
                elif poor > 0:
                    st.markdown(f"<div class='insight-box insight-warning'>⚠️ {line} has {poor} poor-performing operations. Review needed.</div>", unsafe_allow_html=True)
                
except Exception as e:
    st.error(f"Error: {e}")

st.markdown("---")

# Visualizations
st.markdown("## 📈 Advanced Analytics")

tab1, tab2, tab3, tab4 = st.tabs([
    "🎯 Yield Trends", 
    "📊 Quality Distribution",
    "🔥 Performance Heatmap",
    "📉 Comparative Analysis"
])

with tab1:
    st.markdown("### Time-Series Yield Analysis")
    
    try:
        trends = execute_query(f"""
            SELECT 
                toStartOfInterval(timestamp, INTERVAL 1 HOUR) as hour,
                production_line,
                round(avg(actual_yield), 2) as avg_actual,
                round(avg(predicted_yield), 2) as avg_pred,
                round(stddevPop(actual_yield), 2) as variability
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {hours} HOUR
            GROUP BY hour, production_line
            ORDER BY hour
        """)
        
        if trends:
            df = pd.DataFrame(trends, columns=['Hour', 'Line', 'Actual', 'Predicted', 'Variability'])
            
            fig = go.Figure()
            
            for line in df['Line'].unique():
                line_data = df[df['Line'] == line]
                
                # Actual with confidence bands
                fig.add_trace(go.Scatter(
                    x=line_data['Hour'],
                    y=line_data['Actual'],
                    name=f'{line} Actual',
                    mode='lines+markers',
                    line=dict(width=3),
                    marker=dict(size=8)
                ))
                
                # Predicted
                fig.add_trace(go.Scatter(
                    x=line_data['Hour'],
                    y=line_data['Predicted'],
                    name=f'{line} Predicted',
                    mode='lines',
                    line=dict(dash='dash', width=2),
                    opacity=0.7
                ))
            
            # Add target line
            fig.add_hline(y=95, line_dash="dot", line_color="green", 
                         annotation_text="Target: 95%", annotation_position="right")
            
            fig.update_layout(
                title="Yield Performance Over Time",
                xaxis_title="Time",
                yaxis_title="Yield (%)",
                height=500,
                hovermode='x unified',
                template='plotly_white'
            )
            
            st.plotly_chart(fig, width='stretch')
            
            # Insights
            latest_yields = df.groupby('Line')['Actual'].last()
            improving = latest_yields[latest_yields > df.groupby('Line')['Actual'].first()]
            
            if len(improving) > 0:
                st.markdown(f"""
                <div class='insight-box insight-success'>
                    📈 <strong>POSITIVE TREND:</strong> {', '.join(improving.index)} showing improvement in recent hours.
                </div>
                """, unsafe_allow_html=True)
            
    except Exception as e:
        st.error(f"Trend error: {e}")

with tab2:
    st.markdown("### Quality Distribution Analysis")
    
    col1, col2 = st.columns(2)
    
    with col1:
        try:
            quality_dist = execute_query(f"""
                SELECT 
                    quality_flag,
                    count(*) as count,
                    round(avg(actual_yield), 2) as avg_yield
                FROM yield_predictions
                WHERE timestamp >= now() - INTERVAL {hours} HOUR
                GROUP BY quality_flag
                ORDER BY avg_yield DESC
            """)
            
            if quality_dist:
                df_qual = pd.DataFrame(quality_dist, columns=['Quality', 'Count', 'Avg_Yield'])
                
                fig = px.pie(
                    df_qual,
                    names='Quality',
                    values='Count',
                    title='Quality Distribution',
                    color='Quality',
                    color_discrete_map={
                        'EXCELLENT': '#10B981',
                        'GOOD': '#F59E0B',
                        'ACCEPTABLE': '#F97316',
                        'POOR': '#EF4444'
                    },
                    hole=0.4
                )
                
                fig.update_traces(textposition='inside', textinfo='percent+label')
                fig.update_layout(height=400)
                st.plotly_chart(fig, width='stretch')
                
        except Exception as e:
            st.error(f"Error: {e}")
    
    with col2:
        try:
            yield_hist = execute_query(f"""
                SELECT actual_yield, production_line
                FROM yield_predictions
                WHERE timestamp >= now() - INTERVAL {hours} HOUR
            """)
            
            if yield_hist:
                df_hist = pd.DataFrame(yield_hist, columns=['Yield', 'Line'])
                
                fig = px.histogram(
                    df_hist,
                    x='Yield',
                    color='Line',
                    nbins=40,
                    title='Yield Distribution',
                    marginal='box'
                )
                
                fig.update_layout(height=400)
                st.plotly_chart(fig, use_container_width=True)
                
        except Exception as e:
            st.error(f"Error: {e}")

with tab3:
    st.markdown("### Performance Heatmap (Hour × Line)")
    
    try:
        heatmap = execute_query(f"""
            SELECT 
                production_line,
                toHour(timestamp) as hour,
                round(avg(actual_yield), 2) as avg_yield
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {min(hours, 168)} HOUR
            GROUP BY production_line, hour
        """)
        
        if heatmap:
            df_heat = pd.DataFrame(heatmap, columns=['Line', 'Hour', 'Yield'])
            pivot = df_heat.pivot(index='Line', columns='Hour', values='Yield')
            
            fig = px.imshow(
                pivot,
                labels=dict(x="Hour of Day", y="Production Line", color="Yield (%)"),
                color_continuous_scale='RdYlGn',
                aspect="auto",
                title="Hourly Performance Heatmap"
            )
            
            fig.update_layout(height=400)
            st.plotly_chart(fig, use_container_width=True)
            
            # Insights
            best_hours = pivot.mean(axis=0).nlargest(3)
            worst_hours = pivot.mean(axis=0).nsmallest(3)
            
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"""
                <div class='insight-box insight-success'>
                    <strong>🌟 Best Performance Hours:</strong><br>
                    {', '.join([f"{int(h)}:00 ({v:.1f}%)" for h, v in best_hours.items()])}
                </div>
                """, unsafe_allow_html=True)
            
            with col2:
                st.markdown(f"""
                <div class='insight-box insight-warning'>
                    <strong>⚡ Focus Hours:</strong><br>
                    {', '.join([f"{int(h)}:00 ({v:.1f}%)" for h, v in worst_hours.items()])}
                </div>
                """, unsafe_allow_html=True)
            
    except Exception as e:
        st.error(f"Heatmap error: {e}")

with tab4:
    st.markdown("### Multi-Line Comparison")
    
    try:
        comparison = execute_query(f"""
            SELECT 
                production_line,
                round(avg(actual_yield), 2) as avg_yield,
                round(avg(predicted_yield), 2) as avg_pred,
                round(avg(abs(actual_yield - predicted_yield)), 2) as avg_error,
                count(*) as operations,
                round(min(actual_yield), 2) as min_yield,
                round(max(actual_yield), 2) as max_yield
            FROM yield_predictions
            WHERE timestamp >= now() - INTERVAL {hours} HOUR
            GROUP BY production_line
        """)
        
        if comparison:
            df_comp = pd.DataFrame(comparison, columns=[
                'Line', 'Avg Yield', 'Avg Predicted', 'Avg Error', 'Operations', 'Min', 'Max'
            ])
            
            fig = go.Figure()
            
            fig.add_trace(go.Bar(
                name='Actual Yield',
                x=df_comp['Line'],
                y=df_comp['Avg Yield'],
                text=df_comp['Avg Yield'].apply(lambda x: f'{x:.1f}%'),
                textposition='auto',
                marker_color='rgb(102, 126, 234)'
            ))
            
            fig.add_trace(go.Scatter(
                name='Predicted Yield',
                x=df_comp['Line'],
                y=df_comp['Avg Predicted'],
                mode='markers',
                marker=dict(size=15, symbol='diamond', color='rgb(239, 68, 68)')
            ))
            
            fig.add_hline(y=95, line_dash="dash", line_color="green",
                         annotation_text="Target", annotation_position="right")
            
            fig.update_layout(
                title="Production Line Comparison",
                xaxis_title="Production Line",
                yaxis_title="Yield (%)",
                height=500,
                template='plotly_white'
            )
            
            st.plotly_chart(fig, use_container_width=True)
            
            # Comparison table (without matplotlib dependency)
            # Add color indicators manually
            def color_yield(val):
                if val >= 95:
                    return 'background-color: #D1FAE5; color: #065F46'
                elif val >= 90:
                    return 'background-color: #FEF3C7; color: #92400E'
                else:
                    return 'background-color: #FEE2E2; color: #991B1B'
            
            styled_df = df_comp.style.applymap(color_yield, subset=['Avg Yield'])
            styled_df = styled_df.format({
                'Avg Yield': '{:.2f}%', 
                'Avg Predicted': '{:.2f}%', 
                'Avg Error': '{:.2f}%', 
                'Operations': '{:,.0f}',
                'Min': '{:.2f}%', 
                'Max': '{:.2f}%'
            })
            
            st.dataframe(styled_df, width='stretch')
            
    except Exception as e:
        st.error(f"Comparison error: {e}")

# Footer
st.markdown("<div style='height: 80px;'></div>", unsafe_allow_html=True)
st.markdown("""
<div class='footer'>
    <div class='footer-content'>
        <div class='footer-brand'>⚡ Powered by DSAi</div>
        <div class='footer-info'>Real-Time AI Analytics | © 2025 | Auto-refresh: 30s</div>
    </div>
</div>
""", unsafe_allow_html=True)

# Auto-refresh every 30 seconds
import time as time_module
time_module.sleep(30)
st.rerun()