from confluent_kafka import Producer
import json
import time
from datetime import datetime
import random

KAFKA_BOOTSTRAP_SERVERS = "localhost:9093"
TOPIC_NAME = "yield_raw_data"

# ALL PRODUCTION LINES
PRODUCTION_LINES = ['MI-A01', 'MI-D01', 'MI-T01', 'MI-P01']

def create_producer():
    conf = {
        'bootstrap.servers': KAFKA_BOOTSTRAP_SERVERS,
        'client.id': 'yield-test-producer'
    }
    return Producer(conf)

def delivery_report(err, msg):
    if err:
        print(f'❌ Delivery failed: {err}')
    else:
        print(f'✅ Message delivered to {msg.topic()} [{msg.partition()}]')

def generate_mock_data():
    """Generate realistic manufacturing yield data for ALL lines"""
    opcodes = [
        'SMT-PICK', 'SMT-PLACE', 'AOI-INSPECT', 'REFLOW-SOLDER', 
        'ICT-TEST', 'FUNCTION-TEST', 'VISUAL-INSPECT', 'X-RAY-INSPECT',
        'WAVE-SOLDER', 'SELECTIVE-SOLDER', 'COATING', 'ASSEMBLY'
    ]
    
    # Pick random line
    line = random.choice(PRODUCTION_LINES)
    
    # Different yield ranges for different lines (simulate reality)
    if line == 'MI-A01':
        yield_base = random.uniform(92, 99)
    elif line == 'MI-D01':
        yield_base = random.uniform(88, 96)
    elif line == 'MI-T01':
        yield_base = random.uniform(90, 97)
    else:  # MI-P01
        yield_base = random.uniform(85, 94)
    
    total_tests = random.randint(80, 150)
    first_pass = int(total_tests * (yield_base / 100))
    total_defects = total_tests - first_pass
    
    return {
        'opcode': random.choice(opcodes),
        'total_tests': total_tests,
        'first_pass': first_pass,
        'total_defects': total_defects,
        'yield_rate': yield_base,
        'production_line': line,
        'timestamp': int(datetime.now().timestamp() * 1000),
        'ingestion_time': int(datetime.now().timestamp() * 1000)
    }

def main():
    producer = create_producer()
    print("🚀 Starting mock data producer...")
    print(f"📡 Kafka: {KAFKA_BOOTSTRAP_SERVERS}")
    print(f"📊 Topic: {TOPIC_NAME}")
    print(f"🏭 Production Lines: {', '.join(PRODUCTION_LINES)}")
    print("⏰ Sending data every 10 seconds...\n")
    
    count = 0
    try:
        while True:
            data = generate_mock_data()
            count += 1
            
            producer.produce(
                topic=TOPIC_NAME,
                value=json.dumps(data).encode('utf-8'),
                key=data['opcode'].encode('utf-8'),
                callback=delivery_report
            )
            
            producer.poll(0)
            print(f"[{count}] Sent: {data['opcode']} | Yield: {data['yield_rate']:.1f}% | Line: {data['production_line']}")
            
            time.sleep(10)
            
    except KeyboardInterrupt:
        print("\n🛑 Stopping producer...")
    finally:
        producer.flush()

if __name__ == "__main__":
    main()