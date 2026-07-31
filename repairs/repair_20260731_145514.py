import sqlite3
import logging
import sys
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

def main():
    logging.info("Opening database at %s", DB_PATH)
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        logging.info("Transaction started")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cursor.rowcount
        logging.info("Rows deleted: %d", deleted_rows)

        # Recompute aggregates for the missing dates
        aggregate_sql = """
            SELECT
                trip_date,
                COUNT(*) AS trip_count,
                SUM(CAST(fare_amount AS REAL)) AS total_fare,
                AVG(CAST(passenger_count AS REAL)) AS avg_passengers
            FROM staging_trips
            WHERE trip_date BETWEEN ? AND ?
            GROUP BY trip_date
        """
        cursor.execute(aggregate_sql, (MISSING_START, MISSING_END))
        rows = cursor.fetchall()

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
                trip_date,                # trip_date
                trip_count,               # trip_count
                total_fare,               # total_fare
                None,                     # total_revenue
                None,                     # avg_fare
                None,                     # avg_distance
                avg_passengers,           # avg_passengers
                None                      # avg_duration_min
            )
            cursor.execute(insert_sql, params)
            inserted_count += 1

        logging.info("Rows inserted: %d", inserted_count)

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        if conn:
            conn.rollback()
            logging.error("Rollback due to error: %s", e)
        else:
            logging.error("Failed to open database: %s", e)
        raise
    finally:
        if conn:
            conn.close()
            logging.info("Database closed")

if __name__ == "__main__":
    main()