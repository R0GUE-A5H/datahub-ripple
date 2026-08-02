import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configuration
DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
SOURCE_TABLE = "staging_trips"
TARGET_TABLE = "mart_daily_summary"
TIMESTAMP_COLUMN = "trip_date"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        logging.info("Transaction started")
        cursor.execute("BEGIN")

        # Delete existing rows in the gap range
        delete_sql = f"""
            DELETE FROM {TARGET_TABLE}
            WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cursor.rowcount
        logging.info("Rows deleted: %s", deleted_rows)

        # Aggregate source data for the missing dates
        agg_sql = f"""
            SELECT
                {TIMESTAMP_COLUMN} AS trip_date,
                COUNT(*) AS trip_count,
                SUM(CAST(fare_amount AS REAL)) AS total_fare,
                AVG(CAST(passenger_count AS REAL)) AS avg_passengers
            FROM {SOURCE_TABLE}
            WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
            GROUP BY {TIMESTAMP_COLUMN}
        """
        cursor.execute(agg_sql, (MISSING_START, MISSING_END))
        aggregated_rows = cursor.fetchall()

        # Prepare insert statement with all target columns
        insert_sql = f"""
            INSERT INTO {TARGET_TABLE} (
                trip_date,
                trip_count,
                total_fare,
                total_revenue,
                avg_fare,
                avg_distance,
                avg_passengers,
                avg_duration_min
            ) VALUES (?,?,?,?,?,?,?,?)
        """

        insert_values = []
        for row in aggregated_rows:
            trip_date, trip_count, total_fare, avg_passengers = row
            insert_values.append((
                trip_date,
                trip_count,
                total_fare,
                None,          # total_revenue (not defined)
                None,          # avg_fare (not defined)
                None,          # avg_distance (not defined)
                avg_passengers,
                None           # avg_duration_min (not defined)
            ))

        cursor.executemany(insert_sql, insert_values)
        logging.info("Rows inserted: %s", len(insert_values))

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        conn.rollback()
        logging.error("Rollback due to error: %s", e)
        raise
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()