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

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

def delete_existing_rows(conn: sqlite3.Connection) -> int:
    sql = f"""
        DELETE FROM {TARGET_TABLE}
        WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
    """
    cur = conn.execute(sql, (MISSING_START, MISSING_END))
    deleted = cur.rowcount
    logging.info(f"Rows deleted: {deleted}")
    return deleted

def compute_aggregates(conn: sqlite3.Connection):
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
    logging.info(f"Aggregated rows computed: {len(rows)}")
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
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    data_to_insert = []
    for row in rows:
        trip_date = row[0]
        trip_count = row[1]
        total_fare = row[2]
        avg_passengers = row[3]
        # Columns without source data are set to NULL
        data_to_insert.append((
            trip_date,
            trip_count,
            total_fare,
            None,   # total_revenue
            None,   # avg_fare
            None,   # avg_distance
            avg_passengers,
            None    # avg_duration_min
        ))
    conn.executemany(insert_sql, data_to_insert)
    logging.info(f"Rows inserted: {len(data_to_insert)}")
    return len(data_to_insert)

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
            logging.warning("No data found to aggregate for the missing date range.")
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