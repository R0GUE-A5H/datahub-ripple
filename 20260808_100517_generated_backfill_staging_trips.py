import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configuration
DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def delete_existing_rows(conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    """Delete rows in the target table that fall inside the missing date range."""
    sql = """
        DELETE FROM staging_trips
        WHERE trip_date BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (start_date, end_date))
    deleted = cur.rowcount
    logging.info("Rows deleted from staging_trips: %d", deleted)
    return deleted


def insert_recomputed_rows(conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    """
    Recompute missing rows from raw_trips and insert them into staging_trips.
    Transformation logic:
        - Filter out rows with null or malformed timestamps.
        - Compute trip_date from pickup datetime.
        - Compute trip_duration_min as minutes between dropoff and pickup.
        - Set pipeline_status to 'processed'.
    """
    # Columns to insert (exactly as defined in the target schema)
    target_columns = [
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
        "pipeline_status",
    ]

    insert_sql = f"""
        INSERT INTO staging_trips ({", ".join(target_columns)})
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
                AS INTEGER
            ) AS trip_duration_min,
            'processed' AS pipeline_status
        FROM raw_trips
        WHERE
            date(tpep_pickup_datetime) BETWEEN ? AND ?
            AND tpep_pickup_datetime IS NOT NULL
            AND tpep_dropoff_datetime IS NOT NULL
            AND julianday(tpep_dropoff_datetime) > julianday(tpep_pickup_datetime)
    """
    cur = conn.execute(insert_sql, (start_date, end_date))
    inserted = cur.rowcount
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
        delete_existing_rows(conn, MISSING_START, MISSING_END)
        insert_recomputed_rows(conn, MISSING_START, MISSING_END)
        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction: %s", e)
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database connection closed")


if __name__ == "__main__":
    main()