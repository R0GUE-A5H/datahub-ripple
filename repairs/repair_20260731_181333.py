import sqlite3
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

DB_PATH = "nyc-taxi/nyc_taxi_pipeline.db"
SOURCE_TABLE = "raw_trips"
TARGET_TABLE = "staging_trips"

# Missing date range (inclusive)
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Target columns in order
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
    "pipeline_status",
]

def parse_datetime(dt_str):
    """Parse datetime string from source. Return datetime or None."""
    if not dt_str:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    return None

def compute_derived_fields(pickup_str, dropoff_str):
    """Compute trip_date, trip_duration_min, pipeline_status."""
    pickup_dt = parse_datetime(pickup_str)
    dropoff_dt = parse_datetime(dropoff_str)

    if not pickup_dt or not dropoff_dt:
        return None, None, None

    trip_date = pickup_dt.date().isoformat()
    duration_min = (dropoff_dt - pickup_dt).total_seconds() / 60.0
    pipeline_status = "processed"
    return trip_date, duration_min, pipeline_status

def main():
    logging.info("Opening database")
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        logging.info("Transaction started")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = f"""
            DELETE FROM {TARGET_TABLE}
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        rows_deleted = cursor.rowcount
        logging.info(f"Rows deleted: {rows_deleted}")

        # Select raw rows for the missing dates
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
                total_amount
            FROM {SOURCE_TABLE}
            WHERE date(tpep_pickup_datetime) BETWEEN ? AND ?
        """
        cursor.execute(select_sql, (MISSING_START, MISSING_END))
        raw_rows = cursor.fetchall()
        logging.info(f"Raw rows fetched for backfill: {len(raw_rows)}")

        insert_sql = f"""
            INSERT INTO {TARGET_TABLE} (
                {', '.join(TARGET_COLUMNS)}
            ) VALUES (
                {', '.join(['?'] * len(TARGET_COLUMNS))}
            )
        """

        rows_inserted = 0
        for row in raw_rows:
            (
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
            ) = row

            trip_date, trip_duration_min, pipeline_status = compute_derived_fields(
                tpep_pickup_datetime, tpep_dropoff_datetime
            )

            # Filter invalid rows (any derived field could not be computed)
            if trip_date is None or trip_duration_min is None or pipeline_status is None:
                logging.warning(
                    f"Skipping invalid row with pickup '{tpep_pickup_datetime}' and dropoff '{tpep_dropoff_datetime}'"
                )
                continue

            insert_values = [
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
                pipeline_status,
            ]

            cursor.execute(insert_sql, insert_values)
            rows_inserted += 1

        logging.info(f"Rows inserted: {rows_inserted}")

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error during backfill, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()