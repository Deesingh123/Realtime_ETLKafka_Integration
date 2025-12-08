from flask import Flask, jsonify
from flask_cors import CORS
from clickhouse_driver import Client

app = Flask(__name__)
CORS(app)

client = Client(host='localhost', port=9000, user='admin', password='admin123', database='yield_db')

@app.route('/api/metrics')
def get_metrics():
    try:
        yields = client.execute("""
            SELECT production_line, argMax(yield_rate, timestamp)
            FROM yield_realtime WHERE timestamp >= now() - INTERVAL 24 HOUR
            GROUP BY production_line
        """)
        count = client.execute("SELECT count(*) FROM yield_realtime WHERE timestamp >= now() - INTERVAL 24 HOUR")[0][0]
        avg = client.execute("SELECT avg(yield_rate) FROM yield_realtime WHERE timestamp >= now() - INTERVAL 24 HOUR")[0][0]
        
        return jsonify({
            'yields': {row[0]: float(row[1]) for row in yields},
            'count': count,
            'average': float(avg) if avg else 0
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recent')
def get_recent():
    try:
        result = client.execute("""
            SELECT timestamp, production_line, opcode, total_tests, first_pass, yield_rate, quality_flag
            FROM yield_realtime ORDER BY timestamp DESC LIMIT 50
        """)
        
        data = [{
            'timestamp': row[0].isoformat(),
            'production_line': row[1],
            'opcode': row[2],
            'total_tests': row[3],
            'first_pass': row[4],
            'yield_rate': float(row[5]),
            'quality_flag': row[6]
        } for row in result]
        
        return jsonify({'data': data})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("🚀 Proxy running on http://localhost:5000")
    app.run(host='0.0.0.0', port=5000)