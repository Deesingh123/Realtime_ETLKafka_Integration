"""
Spark Structured Streaming → Delta Lake
Medallion Architecture: Bronze → Silver → Gold
"""

from pyspark.sql import SparkSession
from pyspark.sql.functions import *
from pyspark.sql.types import *
from delta import *
import logging

# ============================================================
# CONFIGURATION
# ============================================================
KAFKA_BOOTSTRAP_SERVERS = "kafka:9092"
KAFKA_TOPIC = "yield_raw_data"
DELTA_LAKE_PATH = "/data/lake"
CHECKPOINT_PATH = "/data/checkpoints"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================
# SPARK SESSION WITH DELTA LAKE
# ============================================================
def create_spark_session():
    """Initialize Spark with Delta Lake support"""
    builder = SparkSession.builder \
        .appName("YieldDataStreaming") \
        .master("spark://spark-master:7077") \
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension") \
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog") \
        .config("spark.sql.streaming.checkpointLocation", CHECKPOINT_PATH) \
        .config("spark.sql.shuffle.partitions", "4") \
        .config("spark.executor.memory", "2g") \
        .config("spark.driver.memory", "1g")
    
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark

# ============================================================
# BRONZE LAYER: RAW INGESTION
# ============================================================
def ingest_bronze_layer(spark):
    """
    Read from Kafka and write raw data to Bronze layer
    No transformations - just add metadata
    """
    logger.info("Starting Bronze layer ingestion...")
    
    # Define schema matching Avro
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
        .option("maxOffsetsPerTrigger", 1000) \
        .load()
    
    # Parse Avro value (using Schema Registry)
    df_bronze = df_kafka.select(
        from_json(col("value").cast("string"), schema).alias("data"),
        col("timestamp").alias("kafka_timestamp"),
        col("partition"),
        col("offset")
    ).select("data.*", "kafka_timestamp", "partition", "offset")
    
    # Add metadata
    df_bronze = df_bronze \
        .withColumn("bronze_load_time", current_timestamp()) \
        .withColumn("date_partition", to_date(from_unixtime(col("timestamp")/1000)))
    
    # Write to Delta Lake Bronze
    query_bronze = df_bronze \
        .writeStream \
        .format("delta") \
        .outputMode("append") \
        .option("checkpointLocation", f"{CHECKPOINT_PATH}/bronze") \
        .option("path", f"{DELTA_LAKE_PATH}/bronze/yield_data") \
        .partitionBy("date_partition") \
        .trigger(processingTime="30 seconds") \
        .start()
    
    logger.info("Bronze layer streaming started")
    return query_bronze

# ============================================================
# SILVER LAYER: CLEANED & ENRICHED
# ============================================================
def process_silver_layer(spark):
    """
    Read from Bronze, apply data quality rules, enrich
    - Remove duplicates
    - Validate ranges
    - Calculate derived metrics
    """
    logger.info("Starting Silver layer processing...")
    
    df_bronze = spark \
        .readStream \
        .format("delta") \
        .load(f"{DELTA_LAKE_PATH}/bronze/yield_data")
    
    # Data Quality & Enrichment
    df_silver = df_bronze \
        .dropDuplicates(["opcode", "timestamp"]) \
        .filter(col("total_tests") > 0) \
        .filter(col("yield_rate").between(0, 100)) \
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
        .withColumn("silver_load_time", current_timestamp()) \
        .withColumn("hour_partition", hour(from_unixtime(col("timestamp")/1000)))
    
    # Write to Delta Lake Silver
    query_silver = df_silver \
        .writeStream \
        .format("delta") \
        .outputMode("append") \
        .option("checkpointLocation", f"{CHECKPOINT_PATH}/silver") \
        .option("path", f"{DELTA_LAKE_PATH}/silver/yield_data") \
        .partitionBy("date_partition", "production_line") \
        .trigger(processingTime="1 minute") \
        .start()
    
    logger.info("Silver layer streaming started")
    return query_silver

# ============================================================
# GOLD LAYER: AGGREGATED METRICS
# ============================================================
def process_gold_layer(spark):
    """
    Aggregate Silver data for analytics and ML
    - Hourly rollups
    - Daily summaries
    - Production line comparisons
    """
    logger.info("Starting Gold layer processing...")
    
    df_silver = spark \
        .readStream \
        .format("delta") \
        .load(f"{DELTA_LAKE_PATH}/silver/yield_data")
    
    # Hourly Aggregation
    df_gold_hourly = df_silver \
        .withWatermark("bronze_load_time", "1 hour") \
        .groupBy(
            window(col("bronze_load_time"), "1 hour"),
            col("production_line"),
            col("shift"),
            col("date_partition")
        ) \
        .agg(
            count("*").alias("total_operations"),
            sum("total_tests").alias("total_tests_sum"),
            sum("first_pass").alias("total_first_pass"),
            sum("total_defects").alias("total_defects_sum"),
            avg("yield_rate").alias("avg_yield_rate"),
            min("yield_rate").alias("min_yield_rate"),
            max("yield_rate").alias("max_yield_rate"),
            stddev("yield_rate").alias("stddev_yield_rate"),
            countDistinct("opcode").alias("unique_opcodes")
        ) \
        .withColumn("overall_yield",
                   (col("total_first_pass") / col("total_tests_sum") * 100).cast("float")) \
        .withColumn("gold_load_time", current_timestamp())
    
    # Write hourly aggregates
    query_gold_hourly = df_gold_hourly \
        .writeStream \
        .format("delta") \
        .outputMode("append") \
        .option("checkpointLocation", f"{CHECKPOINT_PATH}/gold_hourly") \
        .option("path", f"{DELTA_LAKE_PATH}/gold/yield_hourly") \
        .partitionBy("date_partition") \
        .trigger(processingTime="5 minutes") \
        .start()
    
    logger.info("Gold layer (hourly) streaming started")
    return query_gold_hourly

# ============================================================
# BATCH JOB: DAILY ROLLUPS
# ============================================================
def create_daily_rollups(spark):
    """
    Batch job to create daily summaries from Silver layer
    Run this via cron/Airflow at end of each day
    """
    logger.info("Creating daily rollups...")
    
    df_silver = spark.read.format("delta").load(f"{DELTA_LAKE_PATH}/silver/yield_data")
    
    df_daily = df_silver \
        .groupBy("date_partition", "production_line") \
        .agg(
            count("*").alias("total_operations"),
            sum("total_tests").alias("total_tests"),
            sum("first_pass").alias("total_first_pass"),
            sum("total_defects").alias("total_defects"),
            avg("yield_rate").alias("avg_yield_rate"),
            min("yield_rate").alias("min_yield_rate"),
            max("yield_rate").alias("max_yield_rate")
        ) \
        .withColumn("overall_yield",
                   (col("total_first_pass") / col("total_tests") * 100)) \
        .withColumn("created_at", current_timestamp())
    
    df_daily.write \
        .format("delta") \
        .mode("overwrite") \
        .partitionBy("date_partition") \
        .option("overwriteSchema", "true") \
        .save(f"{DELTA_LAKE_PATH}/gold/yield_daily")
    
    logger.info("Daily rollups completed")

# ============================================================
# MAIN
# ============================================================
def main():
    spark = create_spark_session()
    
    logger.info("=" * 60)
    logger.info("Starting Delta Lake Streaming Pipeline")
    logger.info(f"Kafka: {KAFKA_BOOTSTRAP_SERVERS}")
    logger.info(f"Delta Lake: {DELTA_LAKE_PATH}")
    logger.info("=" * 60)
    
    try:
        # Start all streaming queries
        query_bronze = ingest_bronze_layer(spark)
        query_silver = process_silver_layer(spark)
        query_gold = process_gold_layer(spark)
        
        # Wait for all queries
        query_bronze.awaitTermination()
        query_silver.awaitTermination()
        query_gold.awaitTermination()
        
    except KeyboardInterrupt:
        logger.info("Shutting down gracefully...")
        spark.stop()
    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        raise

if __name__ == "__main__":
    main()