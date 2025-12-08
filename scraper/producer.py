"""
Mock Data Producer - Generates data for ALL production lines
MI-A01, MI-D01, MI-T01, MI-P01
"""

from confluent_kafka import Producer
from confluent_kafka.schema_registry import SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroSerializer
from confluent_kafka.serialization import SerializationContext, MessageField
import json
import time
from datetime import datetime
import random

# Configuration
KAFKA_BOOTSTRAP_SERVERS = "localhost:9093"
SCHEMA_REGISTRY_URL = "http://localhost:8081"
TOPIC_NAME = "yield_raw_data"
SCRAPE_INTERVAL_SECONDS = 10

# Avro Schema
YIELD_SCHEMA = """
{
  "type": "record",
  "name": "YieldData",
  "namespace": "com.manufacturing.yield",
  "fields": [
    {"name": "opcode", "type": "string"},
    {"name": "total_tests", "type": "int"},
    {"name": "first_pass", "type": "int"},
    {"name": "total_defects", "type": "int"},
    {"name": "yield_rate", "type": "float"},
    {"name": "production_line", "type": "string"},
    {"name": "timestamp", "type": "long"},
    {"name": "ingestion_time", "type": "long"}
  ]
}
"""

# ALL Production Lines (from your MES system)
PRODUCTION_LINES = ['MI-A01', 'MI-D01', 'MI-T01', 'MI-P01']

# Operations by line
OPERATIONS = {
    'MI-A01': ['SMT-PICK', 'SMT-PLACE', 'AOI-INSPECT', 'REFLOW-SOLDER'],
    'MI-D01': ['ICT-TEST', 'FUNCTIONAL-TEST', 'VISUAL-INSPECT', 'FINAL-QC'],
    'MI-T01': ['PCB-LOAD', 'COMPONENT-MOUNT', 'WAVE-SOLDER', 'TRIM-CLEAN'],
    'MI-P01': ['ASSEMBLY', 'CALIBRATION', 'BURN-IN', 'PACKAGING']
}

def create_producer():
    """Initialize Kafka producer with Avro serializer"""
    conf = {
        'bootstrap.servers': KAFKA_BOOTSTRAP_SERVERS,
        'client.id': 'yield-producer-all-lines',
        'acks': 'all'
    }
    
    schema_registry_conf = {'url': SCHEMA_REGISTRY_URL}
    schema_registry_client = SchemaRegistryClient(schema_registry_conf)
    
    avro_serializer = AvroSerializer(
        schema_registry_client,
        YIELD_SCHEMA,
        lambda obj, ctx: obj
    )
    
    return Producer(conf), avro_serializer

def delivery_report(err, msg):
    """Callback for delivery reports"""
    if err:
        print(f'❌ Delivery failed: {err}')
    else:
        print(f'✅ Delivered to {msg.topic()} [{msg.partition()}]')

def generate_realistic_data(line):
    """Generate realistic yield data for a production line"""
    
    # Different yield ranges per line
    yield_ranges = {
        'MI-A01': (92.0, 98.5),   # SMT line - high quality
        'MI-D01': (88.0, 95.0),   # Testing line - moderate
        'MI-T01': (85.0, 93.0),   # Wave solder - lower yield
        'MI-P01': (90.0, 96.0)    # Packaging - good yield
    }
    
    min_yield, max_yield = yield_ranges[line]
    operations = OPERATIONS[line]
    
    # Randomly select operation
    opcode = random.choice(operations)
    
    # Generate test counts
    total_tests = random.randint(80, 150)
    
    # Calculate yield
    base_yield = random.uniform(min_yield, max_yield)
    
    # Add some variability based on time of day (shift performance)
    hour = datetime.now().hour
    if 6 <= hour < 14:  # Day shift - best performance
        yield_modifier = random.uniform(0, 2)
    elif 14 <= hour < 22:  # Evening shift
        yield_modifier = random.uniform(-1, 1)
    else:  # Night shift - slightly lower
        yield_modifier = random.uniform(-2, 0)
    
    yield_rate = min(100, max(0, base_yield + yield_modifier))
    
    # Calculate pass/fail
    first_pass = int(total_tests * yield_rate / 100)
    total_defects = total_tests - first_pass
    
    return {
        'opcode': opcode,
        'total_tests': total_tests,
        'first_pass': first_pass,
        'total_defects': total_defects,
        'yield_rate': round(yield_rate, 2),
        'production_line': line,
        'timestamp': int(datetime.now().timestamp() * 1000),
        'ingestion_time': int(datetime.now().timestamp() * 1000)
    }

def main():
    producer, serializer = create_producer()
    
    print("=" * 70)
    print("🚀 MULTI-LINE YIELD DATA PRODUCER STARTED")
    print(f"📡 Kafka: {KAFKA_BOOTSTRAP_SERVERS}")
    print(f"📊 Topic: {TOPIC_NAME}")
    print(f"🏭 Lines: {', '.join(PRODUCTION_LINES)}")
    print(f"⏰ Interval: {SCRAPE_INTERVAL_SECONDS}s")
    print("=" * 70)
    
    message_count = 0
    
    try:
        while True:
            # Generate data for ALL lines in each cycle
            for line in PRODUCTION_LINES:
                data = generate_realistic_data(line)
                message_count += 1
                
                # Serialize and send
                serialized_data = serializer(
                    data,
                    SerializationContext(TOPIC_NAME, MessageField.VALUE)
                )
                
                producer.produce(
                    topic=TOPIC_NAME,
                    value=serialized_data,
                    key=data['opcode'].encode('utf-8'),
                    callback=delivery_report
                )
                
                print(f"[{message_count}] {line}: {data['opcode']} | "
                      f"Tests: {data['total_tests']} | "
                      f"Yield: {data['yield_rate']:.1f}%")
                
                producer.poll(0)
            
            # Wait before next cycle
            print(f"\n💤 Waiting {SCRAPE_INTERVAL_SECONDS}s before next cycle...\n")
            time.sleep(SCRAPE_INTERVAL_SECONDS)
            
    except KeyboardInterrupt:
        print("\n🛑 Stopping producer...")
    finally:
        producer.flush()
        print("👋 Producer closed")

if __name__ == "__main__":
    main()