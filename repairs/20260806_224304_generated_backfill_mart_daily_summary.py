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

def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

def delete_existing_rows(conn: sqlite3.Connection) -> int:
    sql = f"""
        DELETE FROM {TARGET_TABLE}
        WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    deleted = cur.rowcount
    logging.info("Rows deleted from %s: %d", TARGET_TABLE, deleted)
    return deleted

def fetch_aggregated_data(conn: sqlite3.Connection):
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
    logging.info("Aggregated rows fetched: %d", len(rows))
    return rows

def insert_aggregated_rows(conn: sqlite3.Connection, rows):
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
    data_to_insert = [
        (
            row[0],          # trip_date
            row[1],          # trip_count
            row[2],          # total_fare
            row[3],          # avg_passengers
        )
        for row in rows
    ]
    conn.executemany(insert_sql, data_to_insert)
    logging.info("Rows inserted into %s: %d", TARGET_TABLE, len(data_to_insert))

def main():
    setup_logging()
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        logging.info("Transaction started")
        conn.execute("BEGIN")
        delete_existing_rows(conn)
        aggregated_rows = fetch_aggregated_data(conn)
        if aggregated_rows:
            insert_aggregated_rows(conn, aggregated_rows)
        else:
            logging.info("No data to insert for the missing date range.")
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