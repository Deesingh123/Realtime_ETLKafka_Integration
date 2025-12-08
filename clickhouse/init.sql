
CREATE DATABASE IF NOT EXISTS yield_db;

USE yield_db;

CREATE TABLE IF NOT EXISTS yield_realtime (
    opcode String,
    production_line String,
    timestamp DateTime64(3),
    total_tests UInt32,
    first_pass UInt32,
    total_defects UInt32,
    yield_rate Float32,
    defect_rate Float32,
    pass_rate Float32,
    quality_flag String,
    shift String,
    hour UInt8,
    inserted_at DateTime DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMMDD(timestamp)
ORDER BY (production_line, timestamp, opcode)
SETTINGS index_granularity = 8192;