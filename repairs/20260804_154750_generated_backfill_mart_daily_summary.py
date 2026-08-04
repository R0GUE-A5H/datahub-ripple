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

DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
SOURCE_TABLE = "staging_trips"
TARGET_TABLE = "mart_daily_summary"
TIMESTAMP_COL = "trip_date"

# Missing date range (inclusive)
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"


def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            logging.info("Transaction started")
            conn.execute("BEGIN")

            # Delete existing rows in the gap range
            delete_sql = f"""
                DELETE FROM {TARGET_TABLE}
                WHERE {TIMESTAMP_COL} BETWEEN ? AND ?
            """
            cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
            rows_deleted = cur.rowcount
            logging.info("Rows deleted: %d", rows_deleted)

            # Aggregate source data for the missing dates
            agg_sql = f"""
                SELECT
                    {TIMESTAMP_COL} AS trip_date,
                    COUNT(*) AS trip_count,
                    SUM(CAST(fare_amount AS REAL)) AS total_fare,
                    AVG(CAST(passenger_count AS REAL)) AS avg_passengers
                FROM {SOURCE_TABLE}
                WHERE {TIMESTAMP_COL} BETWEEN ? AND ?
                GROUP BY {TIMESTAMP_COL}
                ORDER BY {TIMESTAMP_COL}
            """
            cur = conn.execute(agg_sql, (MISSING_START, MISSING_END))
            rows_to_insert = []
            for row in cur.fetchall():
                trip_date, trip_count, total_fare, avg_passengers = row
                rows_to_insert.append((
                    trip_date,
                    trip_count,
                    total_fare,
                    None,          # total_revenue
                    None,          # avg_fare
                    None,          # avg_distance
                    avg_passengers,
                    None           # avg_duration_min
                ))

            # Insert aggregated rows into target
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
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """
            conn.executemany(insert_sql, rows_to_insert)
            logging.info("Rows inserted: %d", len(rows_to_insert))

            conn.commit()
            logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database closed")


if __name__ == "__main__":
    main()