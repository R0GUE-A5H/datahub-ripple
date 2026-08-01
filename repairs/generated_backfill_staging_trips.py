import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configuration
DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    if not DB_PATH.is_file():
        logging.error("Database file not found: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date >= ? AND trip_date <= ?
        """
        cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cur.rowcount
        logging.info("Rows deleted from staging_trips: %s", deleted_rows)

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
                'processed' AS pipeline_status
            FROM raw_trips
            WHERE
                date(tpep_pickup_datetime) >= ? AND date(tpep_pickup_datetime) <= ?
                AND tpep_pickup_datetime IS NOT NULL
                AND tpep_dropoff_datetime IS NOT NULL
                AND tpep_pickup_datetime <> ''
                AND tpep_dropoff_datetime <> ''
        """
        conn.execute(insert_sql, (MISSING_START, MISSING_END))
        inserted_rows = conn.total_changes  # total changes since BEGIN
        logging.info("Rows inserted into staging_trips: %s", inserted_rows)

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