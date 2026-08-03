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

DB_PATH = Path("/app/nyc-taxi/nyc_taxi_pipeline.db")
SOURCE_TABLE = "staging_trips"
TARGET_TABLE = "mart_daily_summary"
TIMESTAMP_COLUMN = "trip_date"

# Missing date range (inclusive)
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"


def delete_existing_rows(conn: sqlite3.Connection) -> int:
    """Delete rows in the target table that fall within the missing date range."""
    sql = f"""
        DELETE FROM {TARGET_TABLE}
        WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    deleted = cur.rowcount
    logging.info("Rows deleted: %d", deleted)
    return deleted


def compute_aggregates(conn: sqlite3.Connection):
    """Compute aggregates from the source table for the missing dates."""
    sql = f"""
        SELECT
            {TIMESTAMP_COLUMN} AS trip_date,
            COUNT(*) AS trip_count,
            SUM(CAST(fare_amount AS REAL)) AS total_fare,
            AVG(CAST(passenger_count AS REAL)) AS avg_passengers
        FROM {SOURCE_TABLE}
        WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
        GROUP BY {TIMESTAMP_COLUMN}
        ORDER BY {TIMESTAMP_COLUMN}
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
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    to_insert = []
    for row in rows:
        trip_date, trip_count, total_fare, avg_passengers = row
        to_insert.append((
            trip_date,
            trip_count,
            total_fare,
            None,          # total_revenue
            None,          # avg_fare
            None,          # avg_distance
            avg_passengers,
            None           # avg_duration_min
        ))
    conn.executemany(insert_sql, to_insert)
    logging.info("Rows inserted: %d", len(to_insert))


def main():
    logging.info("Opening database at %s", DB_PATH)
    if not DB_PATH.is_file():
        logging.error("Database file not found: %s", DB_PATH)
        return

    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        delete_existing_rows(conn)
        aggregated_rows = compute_aggregates(conn)
        if aggregated_rows:
            insert_aggregated_rows(conn, aggregated_rows)
        else:
            logging.info("No aggregated data to insert for the missing date range")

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