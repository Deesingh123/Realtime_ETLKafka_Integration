import streamlit as st
import pandas as pd
from clickhouse_driver import Client
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import time

st.set_page_config(page_title="Yield Analytics", layout="wide", page_icon="🏭")

# Connection
@st.cache_resource
def get_client():
    return Client(
        host='localhost',
        port=9000,
        user='admin',
        password='admin123',
        database='yield_db'
    )

client = get_client()

# Header
st.markdown("# 🏭 Real-Time Manufacturing Yield Analytics")
st.markdown("## All Production Lines Dashboard")
st.markdown("---")

# Auto-refresh button
if st.button("🔄 Refresh Dashboard"):
    st.cache_resource.clear()
    st.rerun()

# Check data
try:
    total_records = client.execute("SELECT count(*) FROM yield_realtime")[0][0]
    st.success(f"✅ Connected - {total_records} total records")
    
    if total_records == 0:
        st.warning("⚠️ No data yet. Start the producer!")
        st.stop()
        
except Exception as e:
    st.error(f"❌ Error: {e}")
    st.stop()

# Get all production lines dynamically
try:
    lines_result = client.execute("""
        SELECT DISTINCT production_line 
        FROM yield_realtime 
        ORDER BY production_line
    """)
    all_lines = [row[0] for row in lines_result]
    
    if not all_lines:
        st.warning("No production lines found in data")
        st.stop()
    
except Exception as e:
    st.error(f"Error getting lines: {e}")
    st.stop()

# Dynamic metrics based on available lines
st.markdown("### 📊 Current Yield by Production Line")

# Create columns dynamically
cols = st.columns(len(all_lines))

yields_result = client.execute("""
    SELECT production_line, argMax(yield_rate, timestamp)
    FROM yield_realtime
    WHERE timestamp >= now() - INTERVAL 1 HOUR
    GROUP BY production_line
    ORDER BY production_line
""")

yields_dict = {row[0]: row[1] for row in yields_result}

for idx, line in enumerate(all_lines):
    with cols[idx]:
        yield_val = yields_dict.get(line, 0)
        delta_color = "normal" if yield_val >= 90 else "inverse"
        st.metric(
            f"🏭 {line}",
            f"{yield_val:.1f}%",
            delta=f"{yield_val - 90:.1f}%" if yield_val > 0 else None,
            delta_color=delta_color
        )

# Summary metrics
st.markdown("---")
col1, col2, col3 = st.columns(3)

with col1:
    count = client.execute(
        "SELECT count(*) FROM yield_realtime WHERE timestamp >= now() - INTERVAL 1 HOUR"
    )[0][0]
    st.metric("📊 Records (1h)", f"{count:,}")

with col2:
    avg = client.execute(
        "SELECT avg(yield_rate) FROM yield_realtime WHERE timestamp >= now() - INTERVAL 1 HOUR"
    )[0][0]
    st.metric("📈 Overall Avg Yield", f"{avg:.1f}%" if avg else "N/A")

with col3:
    poor_count = client.execute(
        "SELECT count(*) FROM yield_realtime WHERE quality_flag = 'POOR' AND timestamp >= now() - INTERVAL 1 HOUR"
    )[0][0]
    st.metric("⚠️ Poor Quality Count", poor_count, delta_color="inverse")

# Chart 1: Yield trend for ALL lines
st.markdown("### 📈 Real-Time Yield Trend (Last 1 Hour)")

try:
    result = client.execute("""
        SELECT timestamp, production_line, yield_rate
        FROM yield_realtime
        WHERE timestamp >= now() - INTERVAL 1 HOUR
        ORDER BY timestamp ASC
    """)
    
    if result:
        df = pd.DataFrame(result, columns=['timestamp', 'production_line', 'yield_rate'])
        
        fig = px.line(
            df, 
            x='timestamp', 
            y='yield_rate', 
            color='production_line',
            title='Yield Rate by Production Line',
            labels={'yield_rate': 'Yield %', 'timestamp': 'Time'},
            markers=True
        )
        
        # Add target line
        fig.add_hline(y=90, line_dash="dash", line_color="red", 
                     annotation_text="Target: 90%")
        
        fig.update_layout(height=450, hovermode='x unified')
        st.plotly_chart(fig, use_container_width=True, key="yield_trend_chart")
    else:
        st.info("No data available")
        
except Exception as e:
    st.error(f"Chart error: {e}")

# Chart 2: Production line comparison
col1, col2 = st.columns(2)

with col1:
    st.markdown("### 🏭 Line Comparison (Last Hour)")
    try:
        result = client.execute("""
            SELECT 
                production_line,
                avg(yield_rate) as avg_yield,
                sum(total_tests) as total_tests,
                sum(total_defects) as total_defects
            FROM yield_realtime
            WHERE timestamp >= now() - INTERVAL 1 HOUR
            GROUP BY production_line
            ORDER BY avg_yield DESC
        """)
        
        if result:
            df = pd.DataFrame(result, columns=['Line', 'Avg Yield', 'Tests', 'Defects'])
            
            fig = px.bar(
                df, 
                x='Line', 
                y='Avg Yield',
                color='Avg Yield',
                color_continuous_scale='RdYlGn',
                text='Avg Yield'
            )
            fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
            fig.update_layout(height=400, showlegend=False)
            st.plotly_chart(fig, use_container_width=True, key="line_comparison_chart")
        else:
            st.info("No data")
    except Exception as e:
        st.error(f"Error: {e}")

with col2:
    st.markdown("### 📊 Quality Distribution")
    try:
        result = client.execute("""
            SELECT quality_flag, count(*) as count
            FROM yield_realtime
            WHERE timestamp >= now() - INTERVAL 1 HOUR
            GROUP BY quality_flag
            ORDER BY count DESC
        """)
        
        if result:
            df = pd.DataFrame(result, columns=['Status', 'Count'])
            
            colors = {
                'EXCELLENT': '#10b981',
                'GOOD': '#fbbf24',
                'ACCEPTABLE': '#f97316',
                'POOR': '#ef4444'
            }
            
            fig = px.pie(
                df, 
                values='Count', 
                names='Status',
                color='Status',
                color_discrete_map=colors
            )
            fig.update_layout(height=400)
            st.plotly_chart(fig, use_container_width=True, key="quality_pie_chart")
        else:
            st.info("No data")
    except Exception as e:
        st.error(f"Error: {e}")

# Chart 3: Operations breakdown
st.markdown("### 🔧 Operations Performance")

try:
    result = client.execute("""
        SELECT 
            opcode,
            production_line,
            avg(yield_rate) as avg_yield,
            count(*) as operation_count
        FROM yield_realtime
        WHERE timestamp >= now() - INTERVAL 1 HOUR
        GROUP BY opcode, production_line
        ORDER BY avg_yield DESC
        LIMIT 20
    """)
    
    if result:
        df = pd.DataFrame(result, columns=['Operation', 'Line', 'Avg Yield', 'Count'])
        
        fig = px.bar(
            df,
            x='Operation',
            y='Avg Yield',
            color='Line',
            barmode='group',
            text='Avg Yield'
        )
        fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
        fig.update_layout(height=400, xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True, key="operations_chart")
    else:
        st.info("No operations data")
except Exception as e:
    st.error(f"Error: {e}")

# Recent records table
st.markdown("### 📋 Latest Records (All Lines)")

try:
    result = client.execute("""
        SELECT 
            timestamp,
            production_line,
            opcode,
            total_tests,
            first_pass,
            total_defects,
            yield_rate,
            quality_flag
        FROM yield_realtime
        ORDER BY timestamp DESC
        LIMIT 50
    """)
    
    if result:
        df = pd.DataFrame(result, columns=[
            'Timestamp', 'Line', 'Operation', 'Tests', 
            'Pass', 'Defects', 'Yield %', 'Status'
        ])
        
        # Color code by status
        def color_status(val):
            if val == 'EXCELLENT':
                return 'background-color: #10b981; color: white'
            elif val == 'GOOD':
                return 'background-color: #fbbf24'
            elif val == 'POOR':
                return 'background-color: #ef4444; color: white'
            return ''
        
        styled_df = df.style.applymap(color_status, subset=['Status'])
        st.dataframe(styled_df, use_container_width=True, height=400)
    else:
        st.info("No records")
        
except Exception as e:
    st.error(f"Table error: {e}")

# Footer with stats
st.markdown("---")
try:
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
    <div style='text-align: center; padding: 20px; background: #f0f0f0; border-radius: 10px;'>
        <strong>System Statistics:</strong> 
        Total Records: {stats[0]:,} | 
        Active Lines: {stats[1]} | 
        Operations: {stats[2]} | 
        Data Range: {stats[3]} → {stats[4]}
    </div>
    """, unsafe_allow_html=True)
    
except Exception as e:
    pass