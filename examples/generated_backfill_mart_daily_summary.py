import sqlite3
import logging
import datetime
import os
import sys
from pathlib import Path
from contextlib import closing
from typing import List, Tuple

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

DB_PATH = Path(r"D:\Projects\datahub_hackathon\nyc-taxi\nyc_taxi_pipeline.db")
MISSING_START = datetime.date(2016, 3, 2)
MISSING_END = datetime.date(2016, 3, 10)

def delete_existing_rows(conn: sqlite3.Connection) -> int:
    """Delete rows in the target table that fall within the missing date range."""
    sql = """
        DELETE FROM mart_daily_summary
        WHERE trip_date BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
    deleted = cur.rowcount
    logging.info(f"Rows deleted from mart_daily_summary: {deleted}")
    return deleted

def compute_aggregates(conn: sqlite3.Connection) -> List[Tuple]:
    """Aggregate source data for the missing dates."""
    sql = """
        SELECT
            trip_date,
            COUNT(*) AS trip_count,
            SUM(CAST(fare_amount AS REAL)) AS total_fare,
            AVG(CAST(passenger_count AS REAL)) AS avg_passengers
        FROM staging_trips
        WHERE trip_date BETWEEN ? AND ?
        GROUP BY trip_date
    """
    cur = conn.execute(sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
    rows = cur.fetchall()
    return rows

def insert_aggregated_rows(conn: sqlite3.Connection, rows: List[Tuple]) -> int:
    """Insert aggregated rows into the target table."""
    sql = """
        INSERT INTO mart_daily_summary
        (trip_date, trip_count, total_fare, total_revenue,
         avg_fare, avg_distance, avg_passengers, avg_duration_min)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    data_to_insert = []
    for row in rows:
        trip_date, trip_count, total_fare, avg_passengers = row
        data_to_insert.append((
            trip_date,               # trip_date
            trip_count,              # trip_count
            total_fare,              # total_fare
            None,                    # total_revenue
            None,                    # avg_fare
            None,                    # avg_distance
            avg_passengers,          # avg_passengers
            None                     # avg_duration_min
        ))
    cur = conn.executemany(sql, data_to_insert)
    inserted = cur.rowcount if cur.rowcount != -1 else len(data_to_insert)
    logging.info(f"Rows inserted into mart_daily_summary: {inserted}")
    return inserted

def main() -> None:
    logging.info(f"Opening database at {DB_PATH}")
    if not DB_PATH.is_file():
        logging.error(f"Database file not found: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    try:
        logging.info("Starting transaction")
        conn.execute("BEGIN")

        delete_existing_rows(conn)
        aggregated_rows = compute_aggregates(conn)

        if not aggregated_rows:
            logging.warning("No source data found for the missing date range.")
        else:
            insert_aggregated_rows(conn, aggregated_rows)

        conn.commit()
        logging.info("Transaction committed successfully")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database connection closed")

if __name__ == "__main__":
    main()