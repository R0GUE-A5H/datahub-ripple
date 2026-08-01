import sqlite3
import logging
import datetime
import os
import sys
from pathlib import Path
from contextlib import closing

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)

DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
START_DATE = datetime.date(2016, 3, 2)
END_DATE = datetime.date(2016, 3, 10)


def parse_datetime(dt_str: str) -> datetime.datetime | None:
    """Parse ISO-like datetime strings; return None if parsing fails."""
    try:
        # SQLite stores TEXT; assume ISO format or a format accepted by fromisoformat
        return datetime.datetime.fromisoformat(dt_str)
    except Exception:
        return None


def main() -> None:
    if not DB_PATH.is_file():
        logging.error("Database file not found at %s", DB_PATH)
        sys.exit(1)

    logging.info("Opening database %s", DB_PATH)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    try:
        logging.info("Starting transaction")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
        """
        cur_del = conn.execute(
            delete_sql,
            (START_DATE.isoformat(), END_DATE.isoformat()),
        )
        logging.info("Rows deleted from staging_trips: %d", cur_del.rowcount)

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
        cur_sel = conn.execute(
            select_sql,
            (START_DATE.isoformat(), END_DATE.isoformat()),
        )
        rows = cur_sel.fetchall()
        logging.info("Raw rows fetched for backfill: %d", len(rows))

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
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
        """

        inserted = 0
        for row in rows:
            pickup_dt = parse_datetime(row["tpep_pickup_datetime"])
            dropoff_dt = parse_datetime(row["tpep_dropoff_datetime"])

            # Filter invalid rows: both datetimes must be parseable and dropoff after pickup
            if not pickup_dt or not dropoff_dt or dropoff_dt <= pickup_dt:
                continue

            trip_date = pickup_dt.date().isoformat()
            duration_min = (dropoff_dt - pickup_dt).total_seconds() / 60.0

            params = (
                row["VendorID"],
                row["tpep_pickup_datetime"],
                row["tpep_dropoff_datetime"],
                row["passenger_count"],
                row["trip_distance"],
                row["pickup_longitude"],
                row["pickup_latitude"],
                row["RateCodeID"],
                row["store_and_fwd_flag"],
                row["dropoff_longitude"],
                row["dropoff_latitude"],
                row["payment_type"],
                row["fare_amount"],
                row["extra"],
                row["mta_tax"],
                row["tip_amount"],
                row["tolls_amount"],
                row["improvement_surcharge"],
                row["total_amount"],
                trip_date,
                duration_min,
                "processed",
            )
            conn.execute(insert_sql, params)
            inserted += 1

        logging.info("Rows inserted into staging_trips: %d", inserted)

        conn.commit()
        logging.info("Transaction committed successfully")
    except Exception as e:
        logging.exception("Error during backfill, rolling back transaction: %s", e)
        conn.rollback()
        logging.info("Transaction rolled back")
        raise
    finally:
        conn.close()
        logging.info("Database connection closed")


if __name__ == "__main__":
    main()