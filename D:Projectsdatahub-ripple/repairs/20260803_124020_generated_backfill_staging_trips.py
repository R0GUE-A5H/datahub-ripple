import sqlite3
import logging
from pathlib import Path
from contextlib import closing

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

DB_PATH = Path("/app/nyc-taxi/nyc_taxi_pipeline.db")
SOURCE_TABLE = "raw_trips"
TARGET_TABLE = "staging_trips"
TIMESTAMP_COLUMN = "trip_date"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"


def delete_existing_rows(conn: sqlite3.Connection) -> int:
    """Delete rows in the target table that fall within the missing date range."""
    sql = f"""
        DELETE FROM {TARGET_TABLE}
        WHERE {TIMESTAMP_COLUMN} >= ?
          AND {TIMESTAMP_COLUMN} <= ?
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    deleted = cur.rowcount
    logging.info("Rows deleted from %s: %d", TARGET_TABLE, deleted)
    return deleted


def insert_backfilled_rows(conn: sqlite3.Connection) -> int:
    """Insert recomputed rows from the source table into the target table."""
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
        INSERT INTO {TARGET_TABLE} ({", ".join(target_columns)})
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
            (julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60 AS trip_duration_min,
            'processed' AS pipeline_status
        FROM {SOURCE_TABLE}
        WHERE
            date(tpep_pickup_datetime) >= ?
            AND date(tpep_pickup_datetime) <= ?
            AND tpep_pickup_datetime IS NOT NULL
            AND tpep_dropoff_datetime IS NOT NULL
    """
    cur = conn.execute(insert_sql, (MISSING_START, MISSING_END))
    inserted = cur.rowcount
    logging.info("Rows inserted into %s: %d", TARGET_TABLE, inserted)
    return inserted


def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    if not DB_PATH.is_file():
        logging.error("Database file not found: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        logging.info("Starting transaction")
        conn.execute("BEGIN")
        delete_existing_rows(conn)
        insert_backfilled_rows(conn)
        conn.commit()
        logging.info("Transaction committed successfully")
    except Exception as e:
        logging.exception("Error during backfill, rolling back transaction: %s", e)
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database connection closed")


if __name__ == "__main__":
    main()