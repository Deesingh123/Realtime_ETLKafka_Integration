-- ML Predictions table
CREATE TABLE IF NOT EXISTS yield_db.yield_predictions (
    opcode String,
    production_line String,
    timestamp DateTime64(3),
    total_tests UInt32,
    first_pass UInt32,
    total_defects UInt32,
    actual_yield Float32,
    predicted_yield Float32,
    confidence Float32,
    quality_flag String,
    shift String,
    hour UInt8,
    inserted_at DateTime DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMMDD(timestamp)
ORDER BY (production_line, timestamp, opcode)
SETTINGS index_granularity = 8192;

-- Materialized view for prediction accuracy
CREATE MATERIALIZED VIEW IF NOT EXISTS prediction_accuracy_mv
ENGINE = AggregatingMergeTree()
ORDER BY (production_line, hour)
AS SELECT
    production_line,
    hour,
    avg(abs(actual_yield - predicted_yield)) as avg_error,
    count(*) as prediction_count
FROM yield_predictions
GROUP BY production_line, hour;