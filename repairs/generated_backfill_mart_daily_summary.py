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

TARGET_TABLE = "mart_daily_summary"
SOURCE_TABLE = "staging_trips"

TARGET_COLUMNS = [
    "trip_date",
    "trip_count",
    "total_fare",
    "total_revenue",
    "avg_fare",
    "avg_distance",
    "avg_passengers",
    "avg_duration_min"
]

def backfill():
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            logging.info("Transaction started")
            conn.execute("BEGIN")

            # Delete existing rows in the missing date range
            delete_sql = f"""
                DELETE FROM {TARGET_TABLE}
                WHERE trip_date BETWEEN ? AND ?
            """
            cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
            deleted_rows = cur.rowcount
            logging.info("Rows deleted: %d", deleted_rows)

            # Aggregate source data for the missing dates
            agg_sql = f"""
                SELECT
                    trip_date,
                    COUNT(*) AS trip_count,
                    SUM(CAST(fare_amount AS REAL)) AS total_fare,
                    AVG(CAST(passenger_count AS REAL)) AS avg_passengers
                FROM {SOURCE_TABLE}
                WHERE trip_date BETWEEN ? AND ?
                GROUP BY trip_date
                ORDER BY trip_date
            """
            cur = conn.execute(agg_sql, (MISSING_START, MISSING_END))
            rows_to_insert = []
            for row in cur.fetchall():
                trip_date, trip_count, total_fare, avg_passengers = row
                rows_to_insert.append((
                    trip_date,                # trip_date
                    trip_count,              # trip_count
                    total_fare,              # total_fare
                    None,                    # total_revenue
                    None,                    # avg_fare
                    None,                    # avg_distance
                    avg_passengers,          # avg_passengers
                    None                     # avg_duration_min
                ))

            if rows_to_insert:
                placeholders = ", ".join(["?"] * len(TARGET_COLUMNS))
                insert_sql = f"""
                    INSERT INTO {TARGET_TABLE} ({", ".join(TARGET_COLUMNS)})
                    VALUES ({placeholders})
                """
                conn.executemany(insert_sql, rows_to_insert)
                logging.info("Rows inserted: %d", len(rows_to_insert))
            else:
                logging.info("No rows to insert for the missing date range")

            conn.commit()
            logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error during backfill, rolling back transaction")
        conn.rollback()
        raise
    finally:
        conn.close()
        logging.info("Database closed")

def main():
    backfill()

if __name__ == "__main__":
    main()