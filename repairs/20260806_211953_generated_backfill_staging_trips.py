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
START_DATE = "2016-03-02"
END_DATE = "2016-03-10"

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
        cur = conn.execute(delete_sql, (START_DATE, END_DATE))
        logging.info("Rows deleted from staging_trips: %d", cur.rowcount)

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
                CAST((julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60 AS INTEGER) AS trip_duration_min,
                'processed' AS pipeline_status
            FROM raw_trips
            WHERE
                tpep_pickup_datetime IS NOT NULL
                AND tpep_dropoff_datetime IS NOT NULL
                AND DATE(tpep_pickup_datetime) BETWEEN ? AND ?
        """
        cur = conn.execute(select_sql, (START_DATE, END_DATE))
        rows = cur.fetchall()
        logging.info("Rows fetched from raw_trips for backfill: %d", len(rows))

        if rows:
            placeholders = ", ".join(["?"] * len(TARGET_COLUMNS))
            insert_sql = f"""
                INSERT INTO staging_trips ({", ".join(TARGET_COLUMNS)})
                VALUES ({placeholders})
            """
            conn.executemany(insert_sql, rows)
            logging.info("Rows inserted into staging_trips: %d", len(rows))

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