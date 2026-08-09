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
    handlers=[logging.StreamHandler()]
)

def delete_existing_rows(conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    """Delete rows in the target table that fall within the missing date range."""
    delete_sql = """
        DELETE FROM mart_daily_summary
        WHERE trip_date BETWEEN ? AND ?
    """
    cur = conn.execute(delete_sql, (start_date, end_date))
    deleted = cur.rowcount
    logging.info("Rows deleted: %d", deleted)
    return deleted

def compute_aggregates(conn: sqlite3.Connection, start_date: str, end_date: str):
    """Yield aggregated rows from the source table for the missing dates."""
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
    cur = conn.execute(agg_sql, (start_date, end_date))
    for row in cur:
        yield {
            "trip_date": row[0],
            "trip_count": row[1],
            "total_fare": row[2],
            "avg_passengers": row[3],
        }

def insert_aggregated_rows(conn: sqlite3.Connection, rows):
    """Insert aggregated rows into the target table."""
    insert_sql = """
        INSERT INTO mart_daily_summary
        (trip_date, trip_count, total_fare, total_revenue, avg_fare,
         avg_distance, avg_passengers, avg_duration_min)
        VALUES (?, ?, ?, NULL, NULL, NULL, ?, NULL)
    """
    total_inserted = 0
    for r in rows:
        conn.execute(
            insert_sql,
            (
                r["trip_date"],
                r["trip_count"],
                r["total_fare"],
                r["avg_passengers"],
            )
        )
        total_inserted += 1
    logging.info("Rows inserted: %d", total_inserted)

def main():
    logging.info("Opening database: %s", DB_PATH)
    conn = None
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Step 1: Delete existing rows in the gap
        delete_existing_rows(conn, MISSING_START, MISSING_END)

        # Step 2: Compute aggregates for missing dates
        aggregated_rows = list(compute_aggregates(conn, MISSING_START, MISSING_END))

        # Step 3: Insert recomputed rows
        insert_aggregated_rows(conn, aggregated_rows)

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        if conn:
            conn.rollback()
            logging.error("Rollback due to error: %s", e)
        else:
            logging.error("Failed to open connection: %s", e)
        raise
    finally:
        if conn:
            conn.close()
            logging.info("Database closed")

if __name__ == "__main__":
    main()