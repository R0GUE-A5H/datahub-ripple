import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configuration
DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    if not DB_PATH.is_file():
        logging.error("Database file not found: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        rows_deleted = cur.rowcount
        logging.info("Rows deleted from mart_daily_summary: %d", rows_deleted)

        # Recompute aggregates from staging_trips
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
        cur = conn.execute(agg_sql, (MISSING_START, MISSING_END))
        rows_to_insert = cur.fetchall()
        logging.info("Rows recomputed for insertion: %d", len(rows_to_insert))

        insert_sql = """
            INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        insert_params = []
        for row in rows_to_insert:
            trip_date, trip_count, total_fare, avg_passengers = row
            insert_params.append((
                trip_date,
                trip_count,
                total_fare,
                None,          # total_revenue
                None,          # avg_fare
                None,          # avg_distance
                avg_passengers,
                None           # avg_duration_min
            ))
        conn.executemany(insert_sql, insert_params)
        logging.info("Rows inserted into mart_daily_summary: %d", len(insert_params))

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        conn.rollback()
        logging.exception("Error occurred, transaction rolled back: %s", e)
    finally:
        conn.close()
        logging.info("Database connection closed")

if __name__ == "__main__":
    main()