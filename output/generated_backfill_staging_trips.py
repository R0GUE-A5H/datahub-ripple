import sqlite3
import logging
from datetime import date
from pathlib import Path
from contextlib import closing

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
MISSING_START = date(2016, 3, 2)
MISSING_END = date(2016, 3, 10)

TARGET_TABLE = "staging_trips"
SOURCE_TABLE = "raw_trips"
TIMESTAMP_COLUMN = "trip_date"


def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            logging.info("Transaction started")
            conn.execute("BEGIN")

            # Delete existing rows in the missing date range
            delete_sql = f"""
                DELETE FROM {TARGET_TABLE}
                WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
            """
            cur = conn.execute(delete_sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
            deleted_rows = cur.rowcount
            logging.info("Rows deleted: %d", deleted_rows)

            # Insert recomputed rows from source
            insert_sql = f"""
                INSERT INTO {TARGET_TABLE} (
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
                    {TIMESTAMP_COLUMN},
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
                    DATE(tpep_pickup_datetime) AS trip_date,
                    CAST((julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60 AS INTEGER) AS trip_duration_min,
                    'processed' AS pipeline_status
                FROM {SOURCE_TABLE}
                WHERE
                    DATE(tpep_pickup_datetime) BETWEEN ? AND ?
                    AND tpep_pickup_datetime IS NOT NULL
                    AND tpep_dropoff_datetime IS NOT NULL
                    AND tpep_pickup_datetime <> ''
                    AND tpep_dropoff_datetime <> ''
            """
            cur = conn.execute(
                insert_sql,
                (MISSING_START.isoformat(), MISSING_END.isoformat())
            )
            inserted_rows = cur.rowcount
            logging.info("Rows inserted: %d", inserted_rows)

            conn.commit()
            logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database closed")


if __name__ == "__main__":
    main()