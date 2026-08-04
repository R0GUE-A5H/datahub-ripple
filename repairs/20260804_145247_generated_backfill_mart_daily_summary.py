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
START_DATE = "2016-03-02"
END_DATE = "2016-03-10"

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        with closing(conn.cursor()) as cur:
            logging.info("Starting transaction")
            cur.execute("BEGIN;")

            # Delete existing rows in the gap range
            delete_sql = """
                DELETE FROM mart_daily_summary
                WHERE trip_date BETWEEN ? AND ?
            """
            cur.execute(delete_sql, (START_DATE, END_DATE))
            deleted_rows = cur.rowcount
            logging.info("Rows deleted: %d", deleted_rows)

            # Aggregate source data for the missing dates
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
            cur.execute(agg_sql, (START_DATE, END_DATE))
            aggregated_rows = cur.fetchall()

            # Prepare insert statement with all target columns
            insert_sql = """
                INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """

            rows_to_insert = []
            for row in aggregated_rows:
                trip_date, trip_count, total_fare, avg_passengers = row
                rows_to_insert.append((
                    trip_date,
                    trip_count,
                    total_fare,
                    None,   # total_revenue
                    None,   # avg_fare
                    None,   # avg_distance
                    avg_passengers,
                    None    # avg_duration_min
                ))

            if rows_to_insert:
                cur.executemany(insert_sql, rows_to_insert)
                logging.info("Rows inserted: %d", cur.rowcount)
            else:
                logging.info("No rows to insert for the missing date range")

            # Commit transaction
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