import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configuration
DB_PATH = Path("/app/nyc-taxi/nyc_taxi_pipeline.db")
SOURCE_TABLE = "staging_trips"
TARGET_TABLE = "mart_daily_summary"
TIMESTAMP_COL = "trip_date"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

def delete_existing_rows(conn):
    sql = f"DELETE FROM {TARGET_TABLE} WHERE {TIMESTAMP_COL} BETWEEN ? AND ?"
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    logging.info("Rows deleted from %s: %d", TARGET_TABLE, cur.rowcount)

def aggregate_source_data(conn):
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
    logging.info("Aggregated rows fetched from %s: %d", SOURCE_TABLE, len(rows))
    return rows

def insert_aggregated_rows(conn, rows):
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
    data_to_insert = []
    for row in rows:
        trip_date, trip_count, total_fare, avg_passengers = row
        data_to_insert.append((
            trip_date,
            trip_count,
            total_fare,
            None,          # total_revenue (not defined)
            None,          # avg_fare (not defined)
            None,          # avg_distance (not defined)
            avg_passengers,
            None           # avg_duration_min (not defined)
        ))
    conn.executemany(insert_sql, data_to_insert)
    logging.info("Rows inserted into %s: %d", TARGET_TABLE, len(data_to_insert))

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
        aggregated_rows = aggregate_source_data(conn)
        if aggregated_rows:
            insert_aggregated_rows(conn, aggregated_rows)
        else:
            logging.warning("No source data found for missing date range %s to %s", MISSING_START, MISSING_END)
        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        conn.rollback()
        logging.exception("Rollback due to error: %s", e)
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()