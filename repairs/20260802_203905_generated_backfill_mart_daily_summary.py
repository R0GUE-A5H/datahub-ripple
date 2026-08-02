import sqlite3
import logging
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

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows in the gap range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        logging.info("Rows deleted: %d", cur.rowcount)

        # Recompute aggregates for the missing dates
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
        cur = conn.execute(agg_sql, (MISSING_START, MISSING_END))
        rows_to_insert = []
        for row in cur.fetchall():
            trip_date, trip_count, total_fare, avg_passengers = row
            # Columns not defined in the transformation logic are set to NULL
            rows_to_insert.append((
                trip_date,          # trip_date
                trip_count,        # trip_count
                total_fare,        # total_fare
                None,              # total_revenue
                None,              # avg_fare
                None,              # avg_distance
                avg_passengers,    # avg_passengers
                None               # avg_duration_min
            ))

        insert_sql = """
            INSERT INTO mart_daily_summary
            (trip_date, trip_count, total_fare, total_revenue,
             avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        conn.executemany(insert_sql, rows_to_insert)
        logging.info("Rows inserted: %d", len(rows_to_insert))

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        conn.rollback()
        logging.error("Rollback due to error: %s", e)
        raise
    finally:
        conn.close()
        logging.info("Database closed")

if __name__ == "__main__":
    main()