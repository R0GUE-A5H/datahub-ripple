import sqlite3
import logging
from datetime import date
from pathlib import Path
from contextlib import closing

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()]
)

DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = date(2016, 3, 2)
MISSING_END = date(2016, 3, 10)

def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows for the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
        rows_deleted = cur.rowcount
        logging.info("Rows deleted: %d", rows_deleted)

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
        cur = conn.execute(agg_sql, (MISSING_START.isoformat(), MISSING_END.isoformat()))
        aggregated_rows = cur.fetchall()

        # Prepare insert statement with all target columns
        insert_sql = """
            INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        insert_params = []
        for row in aggregated_rows:
            trip_date, trip_count, total_fare, avg_passengers = row
            params = (
                trip_date,                # trip_date
                trip_count,               # trip_count
                total_fare,               # total_fare
                None,                     # total_revenue (not defined in transformation)
                None,                     # avg_fare (not defined)
                None,                     # avg_distance (not defined)
                avg_passengers,           # avg_passengers
                None                      # avg_duration_min (not defined)
            )
            insert_params.append(params)

        if insert_params:
            conn.executemany(insert_sql, insert_params)
            logging.info("Rows inserted: %d", len(insert_params))
        else:
            logging.info("No rows to insert for the missing date range")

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