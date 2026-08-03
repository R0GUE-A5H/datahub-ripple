import sqlite3
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

DB_PATH = Path("/app/nyc-taxi/nyc_taxi_pipeline.db")
START_DATE = "2016-03-02"
END_DATE = "2016-03-10"

def main() -> None:
    logger = logging.getLogger(__name__)
    logger.info("Opening database at %s", DB_PATH)

    if not DB_PATH.is_file():
        logger.error("Database file does not exist: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        logger.info("Transaction started")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (START_DATE, END_DATE))
        rows_deleted = cur.rowcount
        logger.info("Rows deleted from staging_trips: %d", rows_deleted)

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
                DATE(tpep_pickup_datetime) AS trip_date,
                CAST(
                    (julianday(tpep_dropoff_datetime) - julianday(tpep_pickup_datetime)) * 24 * 60
                    AS INTEGER
                ) AS trip_duration_min,
                NULL AS pipeline_status
            FROM raw_trips
            WHERE
                DATE(tpep_pickup_datetime) BETWEEN ? AND ?
                AND tpep_pickup_datetime IS NOT NULL
                AND tpep_dropoff_datetime IS NOT NULL
        """
        cur = conn.execute(insert_sql, (START_DATE, END_DATE))
        rows_inserted = cur.rowcount
        logger.info("Rows inserted into staging_trips: %d", rows_inserted)

        conn.commit()
        logger.info("Commit successful")
    except Exception as e:
        logger.exception("Error during backfill, rolling back: %s", e)
        conn.rollback()
        logger.info("Rollback completed")
    finally:
        conn.close()
        logger.info("Database connection closed")

if __name__ == "__main__":
    main()