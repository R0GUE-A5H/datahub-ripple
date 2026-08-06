import sqlite3
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
START_DATE = "2016-03-02"
END_DATE = "2016-03-10"


def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        logging.info("Starting transaction")
        cursor.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (START_DATE, END_DATE))
        deleted_rows = cursor.rowcount
        logging.info("Rows deleted from staging_trips: %d", deleted_rows)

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
        cursor.execute(insert_sql, (START_DATE, END_DATE))
        inserted_rows = cursor.rowcount
        logging.info("Rows inserted into staging_trips: %d", inserted_rows)

        # Commit transaction
        conn.commit()
        logging.info("Transaction committed successfully")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database connection closed")


if __name__ == "__main__":
    main()