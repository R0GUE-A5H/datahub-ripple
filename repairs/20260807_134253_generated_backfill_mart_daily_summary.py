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
    delete_sql = """
        DELETE FROM mart_daily_summary
        WHERE trip_date BETWEEN ? AND ?
    """
    cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
    logging.info("Rows deleted from mart_daily_summary: %d", cur.rowcount)

def compute_aggregates(conn: sqlite3.Connection):
    """Compute the required aggregates from the source table for the missing dates."""
    agg_sql = """
        SELECT
            trip_date,
            COUNT(*) AS trip_count,
            SUM(CAST(fare_amount AS REAL)) AS total_fare,
            NULL AS total_revenue,
            NULL AS avg_fare,
            NULL AS avg_distance,
            AVG(CAST(passenger_count AS REAL)) AS avg_passengers,
            NULL AS avg_duration_min
        FROM staging_trips
        WHERE trip_date BETWEEN ? AND ?
        GROUP BY trip_date
        ORDER BY trip_date
    """
    cur = conn.execute(agg_sql, (MISSING_START, MISSING_END))
    rows = cur.fetchall()
    logging.info("Aggregated rows computed: %d", len(rows))
    return rows

def insert_aggregated_rows(conn: sqlite3.Connection, rows):
    """Insert the aggregated rows into the target table."""
    insert_sql = """
        INSERT INTO mart_daily_summary
        (trip_date, trip_count, total_fare, total_revenue, avg_fare,
         avg_distance, avg_passengers, avg_duration_min)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    inserted = 0
    for row in rows:
        # row order matches SELECT columns
        conn.execute(insert_sql, row)
        inserted += 1
    logging.info("Rows inserted into mart_daily_summary: %d", inserted)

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
        logging.exception("Error during backfill, rolling back transaction")
        conn.rollback()
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()