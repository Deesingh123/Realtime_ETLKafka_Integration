"""
Hybrid Kafka Consumer - Handles BOTH JSON and Avro messages
Automatically detects message format
"""

from confluent_kafka import Consumer, KafkaError
from confluent_kafka.schema_registry import SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroDeserializer
from confluent_kafka.serialization import SerializationContext, MessageField
from clickhouse_driver import Client
from datetime import datetime
import json
import logging
import time

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Config
KAFKA_BOOTSTRAP = 'localhost:9093'
TOPIC = 'yield_raw_data'
SCHEMA_REGISTRY_URL = 'http://localhost:8081'
CH_HOST = 'localhost'
CH_PORT = 9000

def get_clickhouse_client():
    """Create ClickHouse client with retry"""
    for attempt in range(3):
        try:
            client = Client(
                host=CH_HOST,
                port=CH_PORT,
                user='admin',
                password='admin123',
                database='yield_db',
                connect_timeout=15,
                send_receive_timeout=60
            )
            client.execute("SELECT 1")
            logger.info("✅ Connected to ClickHouse")
            return client
        except Exception as e:
            if attempt == 2:
                logger.error(f"❌ ClickHouse connection failed: {e}")
                raise
            time.sleep(3)

def get_avro_deserializer():
    """Create Avro deserializer (optional, for Avro messages)"""
    try:
        schema_registry_conf = {'url': SCHEMA_REGISTRY_URL}
        schema_registry_client = SchemaRegistryClient(schema_registry_conf)
        
        # Avro schema for yield data
        avro_schema = """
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
        
        avro_deserializer = AvroDeserializer(
            schema_registry_client,
            avro_schema
        )
        
        logger.info("✅ Avro deserializer initialized")
        return avro_deserializer
    except Exception as e:
        logger.warning(f"⚠️  Avro deserializer not available: {e}")
        logger.info("Will only process JSON messages")
        return None

def safe_decode(data):
    """Safely decode bytes with multiple encoding attempts"""
    if isinstance(data, str):
        return data
    
    # Try different encodings
    encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
    
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, AttributeError):
            continue
    
    # Last resort: decode with errors ignored
    try:
        return data.decode('utf-8', errors='ignore')
    except:
        return None

def parse_message(msg_value, avro_deserializer=None):
    """
    Smart message parser - automatically detects JSON or Avro format
    Returns: dict or None
    """
    
    # Try JSON first (most common for scraped data)
    try:
        decoded = safe_decode(msg_value)
        if decoded:
            data = json.loads(decoded)
            logger.debug("Parsed as JSON")
            return data
    except (json.JSONDecodeError, TypeError):
        pass
    
    # Try Avro if deserializer available
    if avro_deserializer:
        try:
            # Check if message looks like Avro (starts with magic byte)
            if isinstance(msg_value, bytes) and len(msg_value) > 5:
                # Avro messages from Schema Registry start with 0x00 (magic byte)
                if msg_value[0] == 0:
                    data = avro_deserializer(
                        msg_value,
                        SerializationContext(TOPIC, MessageField.VALUE)
                    )
                    logger.debug("Parsed as Avro")
                    return data
        except Exception as e:
            logger.debug(f"Not Avro format: {e}")
    
    # Could not parse
    logger.error(f"Could not parse message (tried JSON and Avro)")
    return None

def validate_data(data):
    """Validate and clean data"""
    if not data:
        return None
    
    try:
        # Required fields
        required = ['opcode', 'total_tests', 'first_pass', 'total_defects', 
                   'yield_rate', 'production_line', 'timestamp']
        
        for field in required:
            if field not in data:
                logger.error(f"Missing field: {field}")
                return None
        
        # Validate numeric fields
        data['total_tests'] = int(data['total_tests'])
        data['first_pass'] = int(data['first_pass'])
        data['total_defects'] = int(data['total_defects'])
        data['yield_rate'] = float(data['yield_rate'])
        data['timestamp'] = int(data['timestamp'])
        
        # Validate ranges
        if data['total_tests'] <= 0:
            return None
        
        if data['yield_rate'] < 0 or data['yield_rate'] > 100:
            logger.warning(f"Invalid yield_rate: {data['yield_rate']}")
            return None
        
        # Clean opcode
        data['opcode'] = ''.join(
            c for c in str(data['opcode']) 
            if c.isalnum() or c in ['-', '_', ' ', '.']
        ).strip()
        
        if not data['opcode']:
            return None
        
        return data
        
    except (ValueError, TypeError) as e:
        logger.error(f"Validation error: {e}")
        return None

def insert_to_clickhouse(client, data):
    """Insert data to ClickHouse"""
    try:
        # Calculate derived metrics
        total_tests = data['total_tests']
        first_pass = data['first_pass']
        total_defects = data['total_defects']
        
        defect_rate = (total_defects / total_tests * 100) if total_tests > 0 else 0.0
        pass_rate = (first_pass / total_tests * 100) if total_tests > 0 else 0.0
        yield_rate = data['yield_rate']
        
        # Quality flag
        if yield_rate >= 95:
            quality_flag = 'EXCELLENT'
        elif yield_rate >= 90:
            quality_flag = 'GOOD'
        elif yield_rate >= 80:
            quality_flag = 'ACCEPTABLE'
        else:
            quality_flag = 'POOR'
        
        # Parse timestamp
        ts = datetime.fromtimestamp(data['timestamp'] / 1000)
        hour = ts.hour
        
        # Determine shift
        if 6 <= hour < 14:
            shift = 'DAY'
        elif 14 <= hour < 22:
            shift = 'EVENING'
        else:
            shift = 'NIGHT'
        
        # Insert
        client.execute(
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
                round(yield_rate, 2),
                round(defect_rate, 2),
                round(pass_rate, 2),
                quality_flag,
                shift,
                hour
            )]
        )
        
        logger.info(
            f"✅ {data['opcode'][:20]:20s} | {data['production_line']:6s} | "
            f"{yield_rate:5.1f}% | {quality_flag:10s}"
        )
        return True
        
    except Exception as e:
        logger.error(f"ClickHouse insert error: {e}")
        return False

def main():
    logger.info("="*70)
    logger.info("🔥 HYBRID KAFKA CONSUMER STARTED (JSON + Avro)")
    logger.info("="*70)
    
    # Initialize
    ch_client = get_clickhouse_client()
    avro_deserializer = get_avro_deserializer()
    
    # Create consumer
    consumer = Consumer({
        'bootstrap.servers': KAFKA_BOOTSTRAP,
        'group.id': 'clickhouse-writer-hybrid',
        'auto.offset.reset': 'latest',
        'enable.auto.commit': True,
        'auto.commit.interval.ms': 5000,
        'session.timeout.ms': 30000,
        'max.poll.interval.ms': 300000
    })
    
    consumer.subscribe([TOPIC])
    logger.info(f"📡 Subscribed to topic: {TOPIC}")
    logger.info("📋 Accepting: JSON and Avro messages")
    
    # Stats
    total_processed = 0
    total_json = 0
    total_avro = 0
    total_errors = 0
    total_inserted = 0
    last_stats_time = time.time()
    
    try:
        while True:
            msg = consumer.poll(timeout=1.0)
            
            if msg is None:
                # Print stats every 60 seconds
                if time.time() - last_stats_time > 60:
                    logger.info(
                        f"📊 Stats: Processed={total_processed} "
                        f"(JSON={total_json}, Avro={total_avro}), "
                        f"Inserted={total_inserted}, Errors={total_errors}"
                    )
                    last_stats_time = time.time()
                continue
            
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    logger.debug(f"Reached end of partition {msg.partition()}")
                else:
                    logger.error(f"Kafka error: {msg.error()}")
                    total_errors += 1
                continue
            
            total_processed += 1
            
            # Parse message (auto-detect format)
            data = parse_message(msg.value(), avro_deserializer)
            
            if data is None:
                total_errors += 1
                continue
            
            # Track message type
            if isinstance(msg.value(), bytes) and len(msg.value()) > 5 and msg.value()[0] == 0:
                total_avro += 1
            else:
                total_json += 1
            
            # Validate
            data = validate_data(data)
            if data is None:
                total_errors += 1
                continue
            
            # Insert
            if insert_to_clickhouse(ch_client, data):
                total_inserted += 1
            else:
                total_errors += 1
                
                # Reconnect on multiple failures
                if total_errors % 10 == 0:
                    logger.warning("⚠️  Multiple errors, reconnecting to ClickHouse...")
                    try:
                        ch_client = get_clickhouse_client()
                    except:
                        logger.error("❌ Could not reconnect")
                        time.sleep(5)
    
    except KeyboardInterrupt:
        logger.info("\n⚠️  Graceful shutdown initiated...")
    
    except Exception as e:
        logger.error(f"\n❌ Fatal error: {e}", exc_info=True)
    
    finally:
        consumer.close()
        logger.info(f"\n📊 Final Stats:")
        logger.info(f"   Total Processed: {total_processed}")
        logger.info(f"   JSON Messages:   {total_json}")
        logger.info(f"   Avro Messages:   {total_avro}")
        logger.info(f"   Total Inserted:  {total_inserted}")
        logger.info(f"   Total Errors:    {total_errors}")
        logger.info("✅ Consumer closed")

if __name__ == "__main__":
    main()