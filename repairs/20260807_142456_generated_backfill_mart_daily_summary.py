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

def delete_existing_rows(conn: sqlite3.Connection) -> int:
    """Delete rows in the target table that fall within the missing date range."""
    cursor = conn.execute(
        """
        DELETE FROM mart_daily_summary
        WHERE trip_date BETWEEN ? AND ?
        """,
        (MISSING_START, MISSING_END)
    )
    deleted = cursor.rowcount
    logging.info(f"Rows deleted from mart_daily_summary: {deleted}")
    return deleted

def compute_aggregates(conn: sqlite3.Connection):
    """Aggregate source data for the missing date range."""
    cursor = conn.execute(
        """
        SELECT
            trip_date,
            COUNT(*) AS trip_count,
            SUM(CAST(fare_amount AS REAL)) AS total_fare,
            AVG(CAST(passenger_count AS REAL)) AS avg_passengers
        FROM staging_trips
        WHERE trip_date BETWEEN ? AND ?
        GROUP BY trip_date
        """,
        (MISSING_START, MISSING_END)
    )
    rows = cursor.fetchall()
    logging.info(f"Aggregated rows computed: {len(rows)}")
    return rows

def insert_aggregated_rows(conn: sqlite3.Connection, rows):
    """Insert aggregated rows into the target table."""
    insert_sql = """
        INSERT INTO mart_daily_summary
        (trip_date, trip_count, total_fare, total_revenue, avg_fare,
         avg_distance, avg_passengers, avg_duration_min)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    to_insert = []
    for row in rows:
        trip_date, trip_count, total_fare, avg_passengers = row
        to_insert.append((
            trip_date,
            trip_count,
            total_fare,
            None,   # total_revenue
            None,   # avg_fare
            None,   # avg_distance
            avg_passengers,
            None    # avg_duration_min
        ))
    conn.executemany(insert_sql, to_insert)
    logging.info(f"Rows inserted into mart_daily_summary: {len(to_insert)}")

def main():
    logging.info(f"Opening database at {DB_PATH}")
    if not DB_PATH.is_file():
        logging.error(f"Database file not found: {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        logging.info("Transaction started")
        conn.execute("BEGIN")
        delete_existing_rows(conn)
        aggregated_rows = compute_aggregates(conn)
        if aggregated_rows:
            insert_aggregated_rows(conn, aggregated_rows)
        else:
            logging.warning("No source data found for the missing date range.")
        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error during backfill, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()