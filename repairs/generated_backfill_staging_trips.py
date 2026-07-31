import sqlite3
import logging
from datetime import datetime

# Configuration
DB_PATH = "nyc-taxi/nyc_taxi_pipeline.db"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

def compute_trip_date(pickup_dt: str) -> str:
    """Extract YYYY-MM-DD from pickup datetime string."""
    return pickup_dt[:10] if pickup_dt else None

def compute_trip_duration_min(pickup_dt: str, dropoff_dt: str) -> float:
    """Calculate trip duration in minutes."""
    try:
        fmt = "%Y-%m-%d %H:%M:%S"
        start = datetime.strptime(pickup_dt, fmt)
        end = datetime.strptime(dropoff_dt, fmt)
        return (end - start).total_seconds() / 60.0
    except Exception:
        return None

def main():
    logging.info("Opening database")
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        rows_deleted = cur.rowcount
        logging.info(f"Rows deleted: {rows_deleted}")

        # Select raw rows for the missing dates
        select_sql = """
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
            FROM raw_trips
            WHERE date(tpep_pickup_datetime) BETWEEN ? AND ?
        """
        cur = conn.execute(select_sql, (MISSING_START, MISSING_END))
        raw_rows = cur.fetchall()
        logging.info(f"Rows fetched from raw_trips: {len(raw_rows)}")

        # Prepare data for insertion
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
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """
        insert_params = []
        for row in raw_rows:
            (
                VendorID,
                pickup_dt,
                dropoff_dt,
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

            # Basic validation: skip rows with missing datetime values
            if not pickup_dt or not dropoff_dt:
                continue

            trip_date = compute_trip_date(pickup_dt)
            trip_duration_min = compute_trip_duration_min(pickup_dt, dropoff_dt)
            pipeline_status = "processed"

            insert_params.append(
                (
                    VendorID,
                    pickup_dt,
                    dropoff_dt,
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
                )
            )

        # Insert recomputed rows
        conn.executemany(insert_sql, insert_params)
        logging.info(f"Rows inserted: {len(insert_params)}")

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        conn.rollback()
        logging.error(f"Rollback due to error: {e}")
        raise
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()