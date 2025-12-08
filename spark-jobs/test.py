from clickhouse_driver import Client
import time

print("Testing ClickHouse connection...")

for attempt in range(5):
    try:
        client = Client(
            host='localhost',
            port=9000,
            user='admin',
            password='admin123',
            database='yield_db',
            connect_timeout=10,
            send_receive_timeout=30
        )
        
        # Test query
        result = client.execute("SELECT 1")
        print(f"✅ Connection successful! Result: {result}")
        
        # Check tables
        tables = client.execute("SHOW TABLES")
        print(f"✅ Tables: {[t[0] for t in tables]}")
        
        # Check yield_realtime count
        count = client.execute("SELECT count(*) FROM yield_realtime")[0][0]
        print(f"✅ yield_realtime has {count} records")
        
        # Check predictions table
        try:
            pred_count = client.execute("SELECT count(*) FROM yield_predictions")[0][0]
            print(f"✅ yield_predictions has {pred_count} records")
        except Exception as e:
            print(f"⚠️ yield_predictions error: {e}")
        
        break
        
    except Exception as e:
        print(f"❌ Attempt {attempt + 1} failed: {e}")
        time.sleep(5)