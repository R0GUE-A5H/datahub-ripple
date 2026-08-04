import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

DB_PATH = Path("/app/nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

def delete_missing_rows(conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    """Delete rows in staging_trips whose trip_date falls within the missing range."""
    cursor = conn.cursor()
    cursor.execute(
        """
        DELETE FROM staging_trips
        WHERE trip_date BETWEEN ? AND ?
        """,
        (start_date, end_date)
    )
    deleted = cursor.rowcount
    logging.info("Rows deleted from staging_trips: %d", deleted)
    return deleted

def insert_backfilled_rows(conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    """Insert recomputed rows from raw_trips into staging_trips for the missing dates."""
    cursor = conn.cursor()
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
            DATE(tpep_pickup_datetime) AS trip_date,
            CAST((julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60 AS INTEGER) AS trip_duration_min,
            NULL AS pipeline_status
        FROM raw_trips
        WHERE
            DATE(tpep_pickup_datetime) BETWEEN ? AND ?
            AND tpep_pickup_datetime IS NOT NULL
            AND tpep_dropoff_datetime IS NOT NULL
            AND tpep_pickup_datetime <> ''
            AND tpep_dropoff_datetime <> ''
    """
    cursor.execute(insert_sql, (start_date, end_date))
    inserted = cursor.rowcount
    logging.info("Rows inserted into staging_trips: %d", inserted)
    return inserted

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    if not DB_PATH.is_file():
        logging.error("Database file not found: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        logging.info("Transaction started")
        conn.execute("BEGIN")
        delete_missing_rows(conn, MISSING_START, MISSING_END)
        insert_backfilled_rows(conn, MISSING_START, MISSING_END)
        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error during backfill, rolling back: %s", e)
        conn.rollback()
        logging.info("Rollback completed")
    finally:
        conn.close()
        logging.info("Database connection closed")

if __name__ == "__main__":
    main()