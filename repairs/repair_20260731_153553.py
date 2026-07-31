import sqlite3
import logging
import sys
from pathlib import Path

# Configuration
DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

def main():
    logger.info("Opening database: %s", DB_PATH)
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        logger.info("Transaction started")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cursor.rowcount
        logger.info("Rows deleted: %d", deleted_rows)

        # Insert recomputed rows from raw_trips
        insert_sql = """
            INSERT INTO staging_trips (
                VendorID,
                tpep_pickup_datetime,
                tpep_dropoff_datetime,
                passenger_count,
                trip_distance,
                pickup_longitude,
                pickup_latitude,
                RateCodeID,
                store_and_fwd_flag,
                dropoff_longitude,
                dropoff_latitude,
                payment_type,
                fare_amount,
                extra,
                mta_tax,
                tip_amount,
                tolls_amount,
                improvement_surcharge,
                total_amount,
                trip_date,
                trip_duration_min,
                pipeline_status
            )
            SELECT
                VendorID,
                tpep_pickup_datetime,
                tpep_dropoff_datetime,
                passenger_count,
                trip_distance,
                pickup_longitude,
                pickup_latitude,
                RateCodeID,
                store_and_fwd_flag,
                dropoff_longitude,
                dropoff_latitude,
                payment_type,
                fare_amount,
                extra,
                mta_tax,
                tip_amount,
                tolls_amount,
                improvement_surcharge,
                total_amount,
                date(tpep_pickup_datetime) AS trip_date,
                CAST((julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60 AS INTEGER) AS trip_duration_min,
                NULL AS pipeline_status
            FROM raw_trips
            WHERE date(tpep_pickup_datetime) BETWEEN ? AND ?
        """
        cursor.execute(insert_sql, (MISSING_START, MISSING_END))
        inserted_rows = cursor.rowcount
        logger.info("Rows inserted: %d", inserted_rows)

        conn.commit()
        logger.info("Commit successful")
    except Exception as e:
        if conn:
            conn.rollback()
        logger.exception("Rollback due to error: %s", e)
        raise
    finally:
        if conn:
            conn.close()
            logger.info("Database closed")

if __name__ == "__main__":
    main()