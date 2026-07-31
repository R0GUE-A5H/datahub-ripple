import sqlite3
import logging
import sys
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Columns in the target schema (order matters for INSERT)
TARGET_COLUMNS = [
    "VendorID",
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "pickup_longitude",
    "pickup_latitude",
    "RateCodeID",
    "store_and_fwd_flag",
    "dropoff_longitude",
    "dropoff_latitude",
    "payment_type",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "trip_date",
    "trip_duration_min",
    "pipeline_status"
]

def main():
    logging.info("Opening database at %s", DB_PATH)
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        logging.info("Transaction started")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        rows_deleted = cursor.rowcount
        logging.info("Rows deleted: %d", rows_deleted)

        # Insert recomputed rows from raw_trips
        insert_sql = f"""
            INSERT INTO staging_trips ({', '.join(TARGET_COLUMNS)})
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
                CAST(
                    (julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60
                AS INTEGER) AS trip_duration_min,
                'processed' AS pipeline_status
            FROM raw_trips
            WHERE
                date(tpep_pickup_datetime) BETWEEN ? AND ?
                AND tpep_pickup_datetime IS NOT NULL
                AND tpep_dropoff_datetime IS NOT NULL
                AND julianday(tpep_dropoff_datetime) > julianday(tpep_pickup_datetime)
        """
        cursor.execute(insert_sql, (MISSING_START, MISSING_END))
        rows_inserted = cursor.rowcount
        logging.info("Rows inserted: %d", rows_inserted)

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        if conn:
            conn.rollback()
            logging.error("Rollback due to error: %s", e)
        else:
            logging.error("Failed to open connection: %s", e)
    finally:
        if conn:
            conn.close()
            logging.info("Database closed")

if __name__ == "__main__":
    main()