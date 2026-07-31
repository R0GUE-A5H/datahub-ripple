import sqlite3
import logging
from contextlib import closing

# Configuration
DB_PATH = "nyc-taxi/nyc_taxi_pipeline.db"
SOURCE_TABLE = "raw_trips"
TARGET_TABLE = "staging_trips"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def main():
    conn = None
    try:
        logging.info("Opening database: %s", DB_PATH)
        conn = sqlite3.connect(DB_PATH)
        conn.isolation_level = None  # We'll manage transactions manually
        cursor = conn.cursor()

        logging.info("Starting transaction")
        cursor.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = f"""
            DELETE FROM {TARGET_TABLE}
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        rows_deleted = cursor.rowcount
        logging.info("Rows deleted from %s: %d", TARGET_TABLE, rows_deleted)

        # Insert recomputed rows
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
                CAST(
                    (julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60
                AS INTEGER) AS trip_duration_min,
                NULL AS pipeline_status
            FROM {SOURCE_TABLE}
            WHERE date(tpep_pickup_datetime) BETWEEN ? AND ?
        """
        cursor.execute(insert_sql, (MISSING_START, MISSING_END))
        rows_inserted = cursor.rowcount
        logging.info("Rows inserted into %s: %d", TARGET_TABLE, rows_inserted)

        # Commit transaction
        conn.commit()
        logging.info("Transaction committed successfully")
    except Exception as e:
        if conn:
            conn.rollback()
            logging.error("Transaction rolled back due to error: %s", e)
        else:
            logging.error("Failed to open database: %s", e)
    finally:
        if conn:
            conn.close()
            logging.info("Database connection closed")


if __name__ == "__main__":
    main()