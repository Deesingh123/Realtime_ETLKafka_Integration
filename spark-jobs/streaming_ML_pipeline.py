"""
Time-Series ML Predictor
- Keeps historical predictions (doesn't delete old ones)
- Only predicts NEW data (not already predicted)
- Shows trends over time
- Valuable insights from accumulated predictions
"""

import pandas as pd
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from datetime import datetime, timedelta
import pickle
import time
import logging
import os
import sys

# Import connection manager
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from clickhouse_manager import execute_query, get_clickhouse_client

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
MODEL_DIR = 'C:/YIELD-REALTIME-PRO/ml'
MODEL_PATH = os.path.join(MODEL_DIR, 'model.pkl')
ENCODERS_PATH = os.path.join(MODEL_DIR, 'encoders.pkl')
MIN_TRAINING_SAMPLES = 50

def train_model():
    """Train ML model on historical data"""
    logger.info("🧠 Training ML model...")
    
    query = """
    SELECT 
        production_line, opcode, total_tests, first_pass,
        total_defects, yield_rate, hour, shift
    FROM yield_realtime
    WHERE timestamp >= now() - INTERVAL 30 DAY
    AND yield_rate > 0 AND total_tests > 0
    ORDER BY timestamp DESC
    """
    
    result = execute_query(query)
    
    if not result or len(result) < MIN_TRAINING_SAMPLES:
        logger.warning(f"Not enough data: {len(result) if result else 0} records")
        return None, None
    
    df = pd.DataFrame(result, columns=[
        'production_line', 'opcode', 'total_tests', 'first_pass',
        'total_defects', 'yield_rate', 'hour', 'shift'
    ])
    
    logger.info(f"Training on {len(df):,} records from last 30 days")
    
    # Calculate features
    df['defect_rate'] = df['total_defects'] / df['total_tests']
    df['pass_rate'] = df['first_pass'] / df['total_tests']
    
    # Encode
    le_line = LabelEncoder()
    le_opcode = LabelEncoder()
    le_shift = LabelEncoder()
    
    df['line_encoded'] = le_line.fit_transform(df['production_line'])
    df['opcode_encoded'] = le_opcode.fit_transform(df['opcode'])
    df['shift_encoded'] = le_shift.fit_transform(df['shift'])
    
    # Feature engineering
    df['defect_ratio'] = df['defect_rate']
    df['pass_ratio'] = df['pass_rate']
    df['hour_sin'] = np.sin(2 * np.pi * df['hour'] / 24)
    df['hour_cos'] = np.cos(2 * np.pi * df['hour'] / 24)
    
    # Features
    features = [
        'total_tests', 'first_pass', 'total_defects', 
        'hour', 'defect_ratio', 'pass_ratio',
        'hour_sin', 'hour_cos',
        'line_encoded', 'opcode_encoded', 'shift_encoded'
    ]
    
    X = df[features]
    y = df['yield_rate']
    
    # Split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
    
    # Train
    model = GradientBoostingRegressor(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42
    )
    
    model.fit(X_train, y_train)
    
    # Evaluate
    test_pred = model.predict(X_test)
    test_rmse = np.sqrt(np.mean((y_test - test_pred) ** 2))
    test_mae = np.mean(np.abs(y_test - test_pred))
    
    logger.info(f"✅ Model trained! RMSE: {test_rmse:.2f}%, MAE: {test_mae:.2f}%")
    
    # Save
    os.makedirs(MODEL_DIR, exist_ok=True)
    
    with open(MODEL_PATH, 'wb') as f:
        pickle.dump(model, f)
    
    with open(ENCODERS_PATH, 'wb') as f:
        pickle.dump({
            'line': le_line,
            'opcode': le_opcode,
            'shift': le_shift
        }, f)
    
    logger.info(f"💾 Model saved")
    
    return model, {'line': le_line, 'opcode': le_opcode, 'shift': le_shift}

def load_model():
    """Load model"""
    try:
        with open(MODEL_PATH, 'rb') as f:
            model = pickle.load(f)
        with open(ENCODERS_PATH, 'rb') as f:
            encoders = pickle.load(f)
        logger.info("📦 Loaded existing model")
        return model, encoders
    except:
        return None, None

def get_last_prediction_time():
    """Get timestamp of last prediction to avoid re-predicting"""
    query = "SELECT max(timestamp) FROM yield_predictions"
    result = execute_query(query)
    
    if result and result[0][0]:
        return result[0][0]
    else:
        # If no predictions exist, start from 24 hours ago
        return datetime.now() - timedelta(hours=24)

def make_predictions(model, encoders):
    """
    Make predictions ONLY for NEW data (time-series approach)
    - Keeps all historical predictions
    - Only predicts data that hasn't been predicted yet
    - Builds up prediction history over time
    """
    
    # Get last prediction timestamp
    last_pred_time = get_last_prediction_time()
    logger.info(f"📅 Last prediction at: {last_pred_time}")
    
    # Query ONLY new data that hasn't been predicted yet
    query = f"""
    SELECT 
        opcode, production_line, timestamp, total_tests,
        first_pass, total_defects, yield_rate, hour, shift, quality_flag
    FROM yield_realtime
    WHERE timestamp > '{last_pred_time.strftime('%Y-%m-%d %H:%M:%S')}'
    ORDER BY timestamp ASC
    LIMIT 10000
    """
    
    result = execute_query(query)
    
    if not result:
        logger.info("✅ No new data to predict (all caught up)")
        return
    
    df = pd.DataFrame(result, columns=[
        'opcode', 'production_line', 'timestamp', 'total_tests',
        'first_pass', 'total_defects', 'yield_rate', 'hour', 'shift', 'quality_flag'
    ])
    
    logger.info(f"🔮 Making predictions for {len(df):,} NEW records")
    logger.info(f"   Time range: {df['timestamp'].min()} to {df['timestamp'].max()}")
    
    # Calculate features
    df['defect_rate'] = df['total_defects'] / df['total_tests']
    df['pass_rate'] = df['first_pass'] / df['total_tests']
    
    # Encode
    def safe_transform(encoder, values):
        known = set(encoder.classes_)
        return [encoder.transform([v])[0] if v in known else -1 for v in values]
    
    df['line_encoded'] = safe_transform(encoders['line'], df['production_line'])
    df['opcode_encoded'] = safe_transform(encoders['opcode'], df['opcode'])
    df['shift_encoded'] = safe_transform(encoders['shift'], df['shift'])
    
    # Remove unknown categories
    df = df[(df['line_encoded'] != -1) & (df['opcode_encoded'] != -1)]
    
    if len(df) == 0:
        logger.warning("⚠️  All records have unknown categories")
        return
    
    # Feature engineering
    df['defect_ratio'] = df['defect_rate']
    df['pass_ratio'] = df['pass_rate']
    df['hour_sin'] = np.sin(2 * np.pi * df['hour'] / 24)
    df['hour_cos'] = np.cos(2 * np.pi * df['hour'] / 24)
    
    # Predict
    features = [
        'total_tests', 'first_pass', 'total_defects', 
        'hour', 'defect_ratio', 'pass_ratio',
        'hour_sin', 'hour_cos',
        'line_encoded', 'opcode_encoded', 'shift_encoded'
    ]
    
    X = df[features]
    predictions = model.predict(X)
    
    df['predicted_yield'] = predictions
    df['confidence'] = abs(df['yield_rate'] - df['predicted_yield'])
    
    # Prepare data for insertion
    data = []
    for _, row in df.iterrows():
        data.append((
            row['opcode'],
            row['production_line'],
            row['timestamp'],
            int(row['total_tests']),
            int(row['first_pass']),
            int(row['total_defects']),
            float(row['yield_rate']),
            float(row['predicted_yield']),
            float(row['confidence']),
            row['quality_flag'],
            row['shift'],
            int(row['hour'])
        ))
    
    # Insert NEW predictions (doesn't delete old ones!)
    if data:
        result = execute_query(
            """
            INSERT INTO yield_predictions
            (opcode, production_line, timestamp, total_tests, first_pass, total_defects,
             actual_yield, predicted_yield, confidence, quality_flag, shift, hour)
            VALUES
            """,
            data
        )
        
        if result is not None:
            logger.info(f"✅ Added {len(data):,} NEW predictions to history")
            
            # Stats
            avg_error = df['confidence'].mean()
            max_error = df['confidence'].max()
            accuracy = (df['confidence'] < 1).sum() / len(df) * 100
            
            logger.info(f"📊 Prediction Quality:")
            logger.info(f"   Avg Error: {avg_error:.2f}%")
            logger.info(f"   Max Error: {max_error:.2f}%")
            logger.info(f"   Accuracy (±1%): {accuracy:.1f}%")
            
            # Show total predictions count
            total_query = "SELECT count(*) FROM yield_predictions"
            total_result = execute_query(total_query)
            if total_result:
                total_preds = total_result[0][0]
                logger.info(f"📈 Total predictions in database: {total_preds:,}")
        else:
            logger.error("❌ Failed to insert predictions")

def cleanup_old_predictions(days=30):
    """
    Optional: Clean up very old predictions (older than X days)
    to keep database size manageable
    """
    query = f"""
    ALTER TABLE yield_predictions
    DELETE WHERE timestamp < now() - INTERVAL {days} DAY
    """
    
    result = execute_query(query)
    if result is not None:
        logger.info(f"🗑️  Cleaned up predictions older than {days} days")

def show_prediction_stats():
    """Show statistics about prediction history"""
    query = """
    SELECT 
        min(timestamp) as oldest,
        max(timestamp) as newest,
        count(*) as total,
        count(DISTINCT production_line) as lines,
        round(avg(abs(actual_yield - predicted_yield)), 2) as avg_error,
        countIf(abs(actual_yield - predicted_yield) < 1) as accurate_within_1pct
    FROM yield_predictions
    """
    
    result = execute_query(query)
    if result and result[0][2] > 0:
        oldest, newest, total, lines, avg_error, accurate = result[0]
        accuracy = (accurate / total * 100) if total > 0 else 0
        
        logger.info(f"\n{'='*70}")
        logger.info(f"📊 PREDICTION HISTORY SUMMARY")
        logger.info(f"{'='*70}")
        logger.info(f"📅 Time Range: {oldest} to {newest}")
        logger.info(f"📈 Total Predictions: {total:,}")
        logger.info(f"🏭 Production Lines: {lines}")
        logger.info(f"📉 Average Error: {avg_error}%")
        logger.info(f"🎯 Accuracy (±1%): {accuracy:.1f}%")
        logger.info(f"{'='*70}\n")

def main():
    logger.info("="*70)
    logger.info("🤖 TIME-SERIES ML PREDICTOR")
    logger.info("📈 Accumulates predictions over time for trend analysis")
    logger.info("="*70)
    
    os.makedirs(MODEL_DIR, exist_ok=True)
    
    # Load or train model
    model, encoders = load_model()
    
    if model is None:
        logger.info("No model found, training new model...")
        model, encoders = train_model()
        if model is None:
            logger.error("❌ Cannot train model")
            time.sleep(60)
            return main()
    
    # Show current prediction stats
    show_prediction_stats()
    
    # Prediction loop
    cycle = 0
    last_train_time = time.time()
    last_cleanup_time = time.time()
    
    while True:
        cycle += 1
        logger.info(f"\n{'='*70}")
        logger.info(f"CYCLE #{cycle} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"{'='*70}")
        
        try:
            make_predictions(model, encoders)
        except Exception as e:
            logger.error(f"❌ Prediction error: {e}")
        
        # Show stats every 10 cycles
        if cycle % 10 == 0:
            show_prediction_stats()
        
        # Retrain every 4 hours (to adapt to new patterns)
        if time.time() - last_train_time > 14400:
            logger.info("🔄 Retraining model with latest data...")
            new_model, new_encoders = train_model()
            if new_model:
                model = new_model
                encoders = new_encoders
                last_train_time = time.time()
        
        # Cleanup old predictions every 24 hours (optional)
        if time.time() - last_cleanup_time > 86400:
            logger.info("🗑️  Running cleanup...")
            cleanup_old_predictions(days=60)  # Keep 60 days
            last_cleanup_time = time.time()
        
        logger.info("💤 Sleeping for 60 seconds...")
        time.sleep(60)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\n⚠️  Stopping...")
        show_prediction_stats()
    except Exception as e:
        logger.error(f"\n❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()