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
    handlers=[logging.StreamHandler(sys.stdout)]
)

DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
MISSING_START = datetime.date(2016, 3, 2)
MISSING_END = datetime.date(2016, 3, 10)

def backfill():
    if not DB_PATH.is_file():
        logging.error("Database file not found at %s", DB_PATH)
        return

    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
        rows_deleted = cur.rowcount
        logging.info("Rows deleted from mart_daily_summary: %d", rows_deleted)

        # Aggregate data from staging_trips for the missing dates
        agg_sql = """
            SELECT
                trip_date,
                COUNT(*) AS trip_count,
                SUM(CAST(fare_amount AS REAL)) AS total_fare,
                AVG(CAST(passenger_count AS REAL)) AS avg_passengers
            FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
            GROUP BY trip_date
        """
        cur = conn.execute(agg_sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
        rows = cur.fetchall()
        logging.info("Aggregated rows to insert: %d", len(rows))

        insert_sql = """
            INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        inserted_count = 0
        for row in rows:
            trip_date, trip_count, total_fare, avg_passengers = row
            params = (
                trip_date,
                trip_count,
                total_fare,
                None,          # total_revenue
                None,          # avg_fare
                None,          # avg_distance
                avg_passengers,
                None           # avg_duration_min
            )
            conn.execute(insert_sql, params)
            inserted_count += 1

        logging.info("Rows inserted into mart_daily_summary: %d", inserted_count)

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error during backfill, rolling back transaction")
        conn.rollback()
        logging.info("Rollback completed")
        raise
    finally:
        conn.close()
        logging.info("Database connection closed")

def main():
    backfill()

if __name__ == "__main__":
    main()