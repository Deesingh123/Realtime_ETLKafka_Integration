"""
Robust Kafka Consumer with UTF-8 Error Handling
"""

from confluent_kafka import Consumer, KafkaError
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
        logger.error(f"Could not decode data: {data}")
        return None

def validate_and_parse_message(msg_value):
    """Validate and parse message with error handling"""
    try:
        # Safely decode
        decoded = safe_decode(msg_value)
        if not decoded:
            logger.error("Could not decode message")
            return None
        
        # Parse JSON
        data = json.loads(decoded)
        
        # Validate required fields
        required_fields = ['opcode', 'total_tests', 'first_pass', 'total_defects', 
                          'yield_rate', 'production_line', 'timestamp']
        
        for field in required_fields:
            if field not in data:
                logger.error(f"Missing field: {field}")
                return None
        
        # Validate numeric fields
        try:
            data['total_tests'] = int(data['total_tests'])
            data['first_pass'] = int(data['first_pass'])
            data['total_defects'] = int(data['total_defects'])
            data['yield_rate'] = float(data['yield_rate'])
            data['timestamp'] = int(data['timestamp'])
        except (ValueError, TypeError) as e:
            logger.error(f"Invalid numeric value: {e}")
            return None
        
        # Validate ranges
        if data['total_tests'] <= 0:
            logger.warning("total_tests <= 0, skipping")
            return None
        
        if data['yield_rate'] < 0 or data['yield_rate'] > 100:
            logger.warning(f"Invalid yield_rate: {data['yield_rate']}")
            return None
        
        # Clean opcode (remove special characters)
        data['opcode'] = ''.join(c for c in str(data['opcode']) if c.isalnum() or c in ['-', '_', ' ']).strip()
        
        if not data['opcode']:
            logger.warning("Empty opcode after cleaning")
            return None
        
        return data
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e}")
        return None
    except Exception as e:
        logger.error(f"Message validation error: {e}")
        return None

def insert_to_clickhouse(client, data):
    """Insert data to ClickHouse with error handling"""
    try:
        # Calculate derived metrics
        total_tests = data['total_tests']
        first_pass = data['first_pass']
        total_defects = data['total_defects']
        
        defect_rate = (total_defects / total_tests * 100) if total_tests > 0 else 0.0
        pass_rate = (first_pass / total_tests * 100) if total_tests > 0 else 0.0
        yield_rate = data['yield_rate']
        
        # Determine quality flag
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
        
        logger.info(f"✅ {data['opcode'][:20]:20s} | {data['production_line']:6s} | {yield_rate:5.1f}% | {quality_flag:10s}")
        return True
        
    except Exception as e:
        logger.error(f"ClickHouse insert error: {e}")
        return False

def main():
    logger.info("="*70)
    logger.info("🔥 ROBUST KAFKA → CLICKHOUSE CONSUMER STARTED")
    logger.info("="*70)
    
    # Initialize ClickHouse client
    ch_client = get_clickhouse_client()
    
    # Create Kafka consumer
    consumer = Consumer({
        'bootstrap.servers': KAFKA_BOOTSTRAP,
        'group.id': 'clickhouse-writer-robust',
        'auto.offset.reset': 'latest',
        'enable.auto.commit': True,
        'auto.commit.interval.ms': 5000,
        'session.timeout.ms': 30000,
        'max.poll.interval.ms': 300000
    })
    
    consumer.subscribe([TOPIC])
    logger.info(f"📡 Subscribed to topic: {TOPIC}")
    
    # Stats
    total_processed = 0
    total_errors = 0
    total_inserted = 0
    last_stats_time = time.time()
    
    try:
        while True:
            msg = consumer.poll(timeout=1.0)
            
            if msg is None:
                # Print stats every 60 seconds
                if time.time() - last_stats_time > 60:
                    logger.info(f"📊 Stats: Processed={total_processed}, Inserted={total_inserted}, Errors={total_errors}")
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
            
            # Parse message
            data = validate_and_parse_message(msg.value())
            
            if data is None:
                total_errors += 1
                continue
            
            # Insert to ClickHouse
            if insert_to_clickhouse(ch_client, data):
                total_inserted += 1
            else:
                total_errors += 1
                
                # Try to reconnect to ClickHouse if multiple failures
                if total_errors % 10 == 0:
                    logger.warning("⚠️  Multiple errors, reconnecting to ClickHouse...")
                    try:
                        ch_client = get_clickhouse_client()
                    except:
                        logger.error("❌ Could not reconnect to ClickHouse")
                        time.sleep(5)
    
    except KeyboardInterrupt:
        logger.info("\n⚠️  Graceful shutdown initiated...")
    
    except Exception as e:
        logger.error(f"\n❌ Fatal error: {e}")
    
    finally:
        consumer.close()
        logger.info(f"\n📊 Final Stats:")
        logger.info(f"   Total Processed: {total_processed}")
        logger.info(f"   Total Inserted:  {total_inserted}")
        logger.info(f"   Total Errors:    {total_errors}")
        logger.info("✅ Consumer closed")

if __name__ == "__main__":
    main()