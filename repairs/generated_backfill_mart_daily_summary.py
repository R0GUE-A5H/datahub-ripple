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

# Constants
DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

def backfill():
    if not DB_PATH.is_file():
        logging.error("Database file not found at %s", DB_PATH)
        return

    conn = sqlite3.connect(DB_PATH)
    try:
        logging.info("Opened database %s", DB_PATH)
        conn.execute("BEGIN;")
        logging.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur_del = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cur_del.rowcount
        logging.info("Rows deleted from mart_daily_summary: %d", deleted_rows)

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
        cur_agg = conn.execute(agg_sql, (MISSING_START, MISSING_END))
        rows = cur_agg.fetchall()
        logging.info("Aggregated rows to insert: %d", len(rows))

        # Prepare insert statement with all target columns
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
        logging.exception("Error during backfill, rolling back: %s", e)
        conn.rollback()
        logging.info("Rollback completed")
    finally:
        conn.close()
        logging.info("Database connection closed")

def main():
    backfill()

if __name__ == "__main__":
    main()