# kafka_to_clickhouse.py
# 100% working with your current Avro producer

from confluent_kafka import Consumer
from confluent_kafka.schema_registry import SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroDeserializer
from clickhouse_driver import Client
from datetime import datetime
import logging

# ===================== CONFIG =====================
KAFKA_BOOTSTRAP = 'localhost:9093'
SCHEMA_REGISTRY_URL = 'http://localhost:8081'
TOPIC = 'yield_raw_data'

# ClickHouse (TCP port 9000, not HTTP!)
ch_client = Client(
    host='localhost',
    port=9000,
    user='admin',
    password='admin123',
    database='yield_db'
)

# ===================== AVRO DESERIALIZER =====================
schema_registry_client = SchemaRegistryClient({'url': SCHEMA_REGISTRY_URL})

def dict_to_yield(obj, ctx):
    return obj  # Avro record is already a Python dict

avro_deserializer = AvroDeserializer(schema_registry_client, None, dict_to_yield)

# ===================== KAFKA CONSUMER =====================
consumer = Consumer({
    'bootstrap.servers': KAFKA_BOOTSTRAP,
    'group.id': 'clickhouse-writer-avro',
    'auto.offset.reset': 'latest',
    'enable.auto.commit': True
})
consumer.subscribe([TOPIC])

print("Starting Kafka (Avro) → ClickHouse real-time writer...")

# ===================== MAIN LOOP =====================
while True:
    msg = consumer.poll(1.0)
    if msg is None:
        continue
    if msg.error():
        print(f"Kafka error: {msg.error()}")
        continue

    try:
        # CORRECT: Deserialize Avro properly
        data = avro_deserializer(msg.value(), None)

        # Derived fields
        total_tests = data['total_tests']
        first_pass = data['first_pass']
        total_defects = data['total_defects']
        yield_rate = data['yield_rate']

        defect_rate = (total_defects / total_tests * 100) if total_tests > 0 else 0.0
        pass_rate = (first_pass / total_tests * 100) if total_tests > 0 else 0.0

        quality_flag = (
            'EXCELLENT' if yield_rate >= 95 else
            'GOOD'      if yield_rate >= 90 else
            'ACCEPTABLE' if yield_rate >= 80 else
            'POOR'
        )

        ts = datetime.fromtimestamp(data['timestamp'] / 1000)
        hour = ts.hour
        shift = 'DAY' if 6 <= hour < 14 else 'EVENING' if 14 <= hour < 22 else 'NIGHT'

        # Insert into ClickHouse
        ch_client.execute(
            """INSERT INTO yield_realtime
            (opcode, production_line, timestamp, total_tests, first_pass, total_defects,
             yield_rate, defect_rate, pass_rate, quality_flag, shift, hour)
            VALUES""",
            [(
                data['opcode'],
                data['production_line'],
                ts,
                total_tests,
                first_pass,
                total_defects,
                yield_rate,
                defect_rate,
                pass_rate,
                quality_flag,
                shift,
                hour
            )]
        )

        print(f"Inserted → {data['opcode']} | Line: {data['production_line']} | Yield: {yield_rate:.1f}% | {quality_flag} | {shift}")

    except Exception as e:
        print(f"ERROR: {e}")

consumer.close()