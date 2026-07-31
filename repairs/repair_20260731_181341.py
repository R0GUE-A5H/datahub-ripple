import sqlite3
import logging
import sys

DB_PATH = "nyc-taxi/nyc_taxi_pipeline.db"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conn = None
    try:
        logging.info("Opening database")
        conn = sqlite3.connect(DB_PATH)
        conn.execute("BEGIN")
        logging.info("Transaction started")

        cur = conn.cursor()

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur.execute(delete_sql, (MISSING_START, MISSING_END))
        logging.info(f"Rows deleted: {cur.rowcount}")

        # Aggregate source data for the missing dates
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
        """
        cur.execute(agg_sql, (MISSING_START, MISSING_END))
        rows_to_insert = cur.fetchall()
        logging.info(f"Rows to insert: {len(rows_to_insert)}")

        # Insert aggregated rows into the target table
        insert_sql = """
            INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        cur.executemany(insert_sql, rows_to_insert)
        logging.info(f"Rows inserted: {len(rows_to_insert)}")

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()
            logging.info("Database closed")

if __name__ == "__main__":
    main()