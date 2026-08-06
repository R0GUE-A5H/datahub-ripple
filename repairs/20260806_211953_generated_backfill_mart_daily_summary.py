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


def delete_existing_rows(conn: sqlite3.Connection):
    """Delete rows in the target table that fall within the missing date range."""
    sql = f"""
        DELETE FROM {TARGET_TABLE}
        WHERE {TIMESTAMP_COL} BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    deleted = cur.rowcount
    logging.info("Rows deleted from %s: %d", TARGET_TABLE, deleted)
    return deleted


def compute_aggregates(conn: sqlite3.Connection):
    """Compute aggregates from the source table for the missing date range."""
    sql = f"""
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
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    rows = cur.fetchall()
    logging.info("Aggregated rows computed: %d", len(rows))
    return rows


def insert_aggregated_rows(conn: sqlite3.Connection, rows):
    """Insert aggregated rows into the target table."""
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
        ) VALUES (?, ?, ?, NULL, NULL, NULL, ?, NULL)
    """
    inserted = 0
    for row in rows:
        trip_date, trip_count, total_fare, avg_passengers = row
        conn.execute(
            insert_sql,
            (trip_date, trip_count, total_fare, avg_passengers)
        )
        inserted += 1
    logging.info("Rows inserted into %s: %d", TARGET_TABLE, inserted)
    return inserted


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
        agg_rows = compute_aggregates(conn)
        if agg_rows:
            insert_aggregated_rows(conn, agg_rows)
        else:
            logging.warning("No data found for the missing date range; nothing to insert.")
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