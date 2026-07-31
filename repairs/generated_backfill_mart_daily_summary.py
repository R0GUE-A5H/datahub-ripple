import sqlite3
import logging
import sys

DB_PATH = "nyc-taxi/nyc_taxi_pipeline.db"
START_DATE = "2016-03-02"
END_DATE = "2016-03-10"

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    conn = None
    try:
        logging.info("Opening database %s", DB_PATH)
        conn = sqlite3.connect(DB_PATH)
        conn.execute("BEGIN")
        logging.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur = conn.execute(delete_sql, (START_DATE, END_DATE))
        logging.info("Rows deleted: %d", cur.rowcount)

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
        rows = conn.execute(agg_sql, (START_DATE, END_DATE)).fetchall()
        if rows:
            insert_sql = """
                INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue, avg_fare,
                 avg_distance, avg_passengers, avg_duration_min)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """
            conn.executemany(insert_sql, rows)
            logging.info("Rows inserted: %d", len(rows))
        else:
            logging.info("No rows to insert for the missing date range")

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        if conn:
            conn.rollback()
        sys.exit(1)
    finally:
        if conn:
            conn.close()
            logging.info("Database closed")

if __name__ == "__main__":
    main()