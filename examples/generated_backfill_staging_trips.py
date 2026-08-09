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

DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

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

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        rows_deleted = cur.rowcount
        logging.info("Rows deleted from staging_trips: %d", rows_deleted)

        # Select and transform rows from raw_trips
        select_sql = f"""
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
                CAST(
                    (strftime('%s', tpep_dropoff_datetime) - strftime('%s', tpep_pickup_datetime))
                    / 60
                AS INTEGER) AS trip_duration_min,
                'processed' AS pipeline_status
            FROM raw_trips
            WHERE DATE(tpep_pickup_datetime) BETWEEN ? AND ?
              AND tpep_pickup_datetime IS NOT NULL
              AND tpep_dropoff_datetime IS NOT NULL
              AND tpep_pickup_datetime <> ''
              AND tpep_dropoff_datetime <> ''
        """
        cur = conn.execute(select_sql, (MISSING_START, MISSING_END))
        rows_to_insert = cur.fetchall()
        logging.info("Rows fetched for backfill: %d", len(rows_to_insert))

        if rows_to_insert:
            placeholders = ", ".join(["?"] * len(TARGET_COLUMNS))
            insert_sql = f"""
                INSERT INTO staging_trips ({", ".join(TARGET_COLUMNS)})
                VALUES ({placeholders})
            """
            conn.executemany(insert_sql, rows_to_insert)
            logging.info("Rows inserted into staging_trips: %d", len(rows_to_insert))
        else:
            logging.info("No rows to insert for the missing date range.")

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database connection closed")

if __name__ == "__main__":
    main()