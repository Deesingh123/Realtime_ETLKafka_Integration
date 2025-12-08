"""
Spark Structured Streaming → ClickHouse
Real-time aggregation for sub-second dashboard queries
"""

from pyspark.sql import SparkSession
from pyspark.sql.functions import *
from pyspark.sql.types import *
from clickhouse_driver import Client
import logging

# ============================================================
# CONFIGURATION
# ============================================================
KAFKA_BOOTSTRAP_SERVERS = "kafka:9092"
KAFKA_TOPIC = "yield_raw_data"
CLICKHOUSE_HOST = "clickhouse"
CLICKHOUSE_PORT = 9000
CLICKHOUSE_DB = "yield_db"
CLICKHOUSE_USER = "admin"
CLICKHOUSE_PASSWORD = "admin123"
CHECKPOINT_PATH = "/data/checkpoints/clickhouse"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================
# CLICKHOUSE CLIENT
# ============================================================
def get_clickhouse_client():
    """Create ClickHouse connection"""
    return Client(
        host=CLICKHOUSE_HOST,
        port=CLICKHOUSE_PORT,
        database=CLICKHOUSE_DB,
        user=CLICKHOUSE_USER,
        password=CLICKHOUSE_PASSWORD
    )

# ============================================================
# SPARK SESSION
# ============================================================
def create_spark_session():
    """Initialize Spark for streaming"""
    spark = SparkSession.builder \
        .appName("YieldStreamingToClickHouse") \
        .master("spark://spark-master:7077") \
        .config("spark.sql.streaming.checkpointLocation", CHECKPOINT_PATH) \
        .config("spark.sql.shuffle.partitions", "4") \
        .config("spark.executor.memory", "2g") \
        .getOrCreate()
    
    spark.sparkContext.setLogLevel("WARN")
    return spark

# ============================================================
# WRITE TO CLICKHOUSE
# ============================================================
def write_to_clickhouse(batch_df, batch_id):
    """
    Batch writer function for foreachBatch
    Inserts aggregated data into ClickHouse
    """
    if batch_df.isEmpty():
        return
    
    try:
        client = get_clickhouse_client()
        
        # Convert to list of tuples for bulk insert
        rows = batch_df.collect()
        data = []
        
        for row in rows:
            data.append((
                row['opcode'],
                row['production_line'],
                row['timestamp'],
                row['total_tests'],
                row['first_pass'],
                row['total_defects'],
                row['yield_rate'],
                row['defect_rate'],
                row['pass_rate'],
                row['quality_flag'],
                row['shift'],
                row['hour']
            ))
        
        # Bulk insert
        insert_query = """
        INSERT INTO yield_realtime 
        (opcode, production_line, timestamp, total_tests, first_pass, 
         total_defects, yield_rate, defect_rate, pass_rate, quality_flag, shift, hour)
        VALUES
        """
        
        client.execute(insert_query, data)
        logger.info(f"Batch {batch_id}: Inserted {len(data)} rows into ClickHouse")
        
    except Exception as e:
        logger.error(f"Failed to write batch {batch_id} to ClickHouse: {e}")
    finally:
        client.disconnect()

# ============================================================
# REAL-TIME AGGREGATION WRITER
# ============================================================
def write_aggregated_to_clickhouse(batch_df, batch_id):
    """
    Write pre-aggregated metrics for faster dashboard queries
    """
    if batch_df.isEmpty():
        return
    
    try:
        client = get_clickhouse_client()
        rows = batch_df.collect()
        data = []
        
        for row in rows:
            data.append((
                row['window_start'],
                row['window_end'],
                row['production_line'],
                row['shift'],
                row['total_operations'],
                row['total_tests_sum'],
                row['total_first_pass'],
                row['total_defects_sum'],
                row['avg_yield_rate'],
                row['min_yield_rate'],
                row['max_yield_rate'],
                row['overall_yield']
            ))
        
        insert_query = """
        INSERT INTO yield_5min_aggregates 
        (window_start, window_end, production_line, shift, total_operations,
         total_tests_sum, total_first_pass, total_defects_sum, avg_yield_rate,
         min_yield_rate, max_yield_rate, overall_yield)
        VALUES
        """
        
        client.execute(insert_query, data)
        logger.info(f"Batch {batch_id}: Inserted {len(data)} aggregated rows")
        
    except Exception as e:
        logger.error(f"Failed to write aggregated batch {batch_id}: {e}")
    finally:
        client.disconnect()

# ============================================================
# STREAMING PIPELINE
# ============================================================
def run_realtime_pipeline(spark):
    """
    Main streaming pipeline:
    1. Read from Kafka
    2. Enrich and transform
    3. Write to ClickHouse for real-time queries
    """
    logger.info("Starting real-time ClickHouse pipeline...")
    
    # Schema definition
    schema = StructType([
        StructField("opcode", StringType(), False),
        StructField("total_tests", IntegerType(), False),
        StructField("first_pass", IntegerType(), False),
        StructField("total_defects", IntegerType(), False),
        StructField("yield_rate", FloatType(), False),
        StructField("production_line", StringType(), False),
        StructField("timestamp", LongType(), False),
        StructField("ingestion_time", LongType(), False)
    ])
    
    # Read from Kafka
    df_kafka = spark \
        .readStream \
        .format("kafka") \
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS) \
        .option("subscribe", KAFKA_TOPIC) \
        .option("startingOffsets", "latest") \
        .load()
    
    # Parse and enrich
    df_enriched = df_kafka.select(
        from_json(col("value").cast("string"), schema).alias("data")
    ).select("data.*") \
        .withColumn("defect_rate",
                   (col("total_defects") / col("total_tests") * 100).cast("float")) \
        .withColumn("pass_rate",
                   (col("first_pass") / col("total_tests") * 100).cast("float")) \
        .withColumn("quality_flag",
                   when(col("yield_rate") >= 95, "EXCELLENT")
                   .when(col("yield_rate") >= 90, "GOOD")
                   .when(col("yield_rate") >= 80, "ACCEPTABLE")
                   .otherwise("POOR")) \
        .withColumn("shift",
                   when(hour(from_unixtime(col("timestamp")/1000)).between(6, 14), "DAY")
                   .when(hour(from_unixtime(col("timestamp")/1000)).between(14, 22), "EVENING")
                   .otherwise("NIGHT")) \
        .withColumn("hour", hour(from_unixtime(col("timestamp")/1000)))
    
    # Write detailed records
    query_detail = df_enriched \
        .writeStream \
        .foreachBatch(write_to_clickhouse) \
        .outputMode("append") \
        .option("checkpointLocation", f"{CHECKPOINT_PATH}/detail") \
        .trigger(processingTime="10 seconds") \
        .start()
    
    logger.info("Detail stream to ClickHouse started")
    return query_detail

# ============================================================
# AGGREGATED PIPELINE (5-minute windows)
# ============================================================
def run_aggregated_pipeline(spark):
    """
    Pre-aggregate data in 5-minute windows for dashboard performance
    """
    logger.info("Starting aggregated ClickHouse pipeline...")
    
    schema = StructType([
        StructField("opcode", StringType(), False),
        StructField("total_tests", IntegerType(), False),
        StructField("first_pass", IntegerType(), False),
        StructField("total_defects", IntegerType(), False),
        StructField("yield_rate", FloatType(), False),
        StructField("production_line", StringType(), False),
        StructField("timestamp", LongType(), False),
        StructField("ingestion_time", LongType(), False)
    ])
    
    df_kafka = spark \
        .readStream \
        .format("kafka") \
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS) \
        .option("subscribe", KAFKA_TOPIC) \
        .option("startingOffsets", "latest") \
        .load()
    
    df_parsed = df_kafka.select(
        from_json(col("value").cast("string"), schema).alias("data")
    ).select("data.*") \
        .withColumn("event_time", from_unixtime(col("timestamp")/1000).cast("timestamp")) \
        .withColumn("shift",
                   when(hour(col("event_time")).between(6, 14), "DAY")
                   .when(hour(col("event_time")).between(14, 22), "EVENING")
                   .otherwise("NIGHT"))
    
    # 5-minute windowed aggregation
    df_aggregated = df_parsed \
        .withWatermark("event_time", "10 minutes") \
        .groupBy(
            window(col("event_time"), "5 minutes"),
            col("production_line"),
            col("shift")
        ) \
        .agg(
            count("*").alias("total_operations"),
            sum("total_tests").alias("total_tests_sum"),
            sum("first_pass").alias("total_first_pass"),
            sum("total_defects").alias("total_defects_sum"),
            avg("yield_rate").alias("avg_yield_rate"),
            min("yield_rate").alias("min_yield_rate"),
            max("yield_rate").alias("max_yield_rate")
        ) \
        .withColumn("overall_yield",
                   (col("total_first_pass") / col("total_tests_sum") * 100).cast("float")) \
        .select(
            col("window.start").alias("window_start"),
            col("window.end").alias("window_end"),
            col("production_line"),
            col("shift"),
            col("total_operations"),
            col("total_tests_sum"),
            col("total_first_pass"),
            col("total_defects_sum"),
            col("avg_yield_rate"),
            col("min_yield_rate"),
            col("max_yield_rate"),
            col("overall_yield")
        )
    
    query_aggregated = df_aggregated \
        .writeStream \
        .foreachBatch(write_aggregated_to_clickhouse) \
        .outputMode("append") \
        .option("checkpointLocation", f"{CHECKPOINT_PATH}/aggregated") \
        .trigger(processingTime="1 minute") \
        .start()
    
    logger.info("Aggregated stream to ClickHouse started")
    return query_aggregated

# ============================================================
# MAIN
# ============================================================
def main():
    spark = create_spark_session()
    
    logger.info("=" * 60)
    logger.info("Starting ClickHouse Real-Time Pipeline")
    logger.info(f"Kafka: {KAFKA_BOOTSTRAP_SERVERS}")
    logger.info(f"ClickHouse: {CLICKHOUSE_HOST}:{CLICKHOUSE_PORT}")
    logger.info("=" * 60)
    
    try:
        # Start both pipelines
        query_detail = run_realtime_pipeline(spark)
        query_aggregated = run_aggregated_pipeline(spark)
        
        # Wait for termination
        query_detail.awaitTermination()
        query_aggregated.awaitTermination()
        
    except KeyboardInterrupt:
        logger.info("Shutting down gracefully...")
        spark.stop()
    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        raise

if __name__ == "__main__":
    main()