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
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

def delete_existing_rows(conn: sqlite3.Connection):
    """Delete rows in the target table that fall within the missing date range."""
    sql = """
        DELETE FROM mart_daily_summary
        WHERE trip_date BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    deleted = cur.rowcount
    logging.info("Rows deleted from mart_daily_summary: %d", deleted)

def compute_aggregates(conn: sqlite3.Connection):
    """Aggregate source data for the missing date range."""
    sql = """
        SELECT
            trip_date,
            COUNT(*) AS trip_count,
            SUM(CAST(fare_amount AS REAL)) AS total_fare,
            AVG(CAST(passenger_count AS REAL)) AS avg_passengers
        FROM staging_trips
        WHERE trip_date BETWEEN ? AND ?
        GROUP BY trip_date
        ORDER BY trip_date
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    return cur.fetchall()

def insert_aggregated_rows(conn: sqlite3.Connection, rows):
    """Insert aggregated rows into the target table."""
    insert_sql = """
        INSERT INTO mart_daily_summary
        (trip_date, trip_count, total_fare, total_revenue,
         avg_fare, avg_distance, avg_passengers, avg_duration_min)
        VALUES (?, ?, ?, NULL, NULL, NULL, ?, NULL)
    """
    data_to_insert = [
        (
            row[0],          # trip_date
            row[1],          # trip_count
            row[2],          # total_fare
            row[3]           # avg_passengers
        )
        for row in rows
    ]
    conn.executemany(insert_sql, data_to_insert)
    logging.info("Rows inserted into mart_daily_summary: %d", len(data_to_insert))

def main():
    logging.info("Opening database at %s", DB_PATH)
    if not DB_PATH.is_file():
        logging.error("Database file not found: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        logging.info("Transaction started")
        conn.execute("BEGIN")
        delete_existing_rows(conn)
        aggregated_rows = compute_aggregates(conn)
        if not aggregated_rows:
            logging.warning("No source data found for the missing date range.")
        else:
            insert_aggregated_rows(conn, aggregated_rows)
        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error during backfill, rolling back: %s", e)
        conn.rollback()
        logging.info("Rollback completed")
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()