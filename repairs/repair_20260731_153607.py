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
        logging.info("Opening database: %s", DB_PATH)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        logging.info("Transaction started")
        conn.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        logging.info("Rows deleted: %d", cursor.rowcount)

        # Aggregate source data for the missing dates
        agg_sql = """
            SELECT
                date(tpep_pickup_datetime) AS trip_date,
                COUNT(*) AS trip_count,
                SUM(CAST(fare_amount AS REAL)) AS total_fare,
                AVG(CAST(passenger_count AS REAL)) AS avg_passengers
            FROM staging_trips
            WHERE date(tpep_pickup_datetime) BETWEEN ? AND ?
            GROUP BY trip_date
        """
        cursor.execute(agg_sql, (MISSING_START, MISSING_END))
        aggregated_rows = cursor.fetchall()

        # Insert recomputed rows into the target table
        insert_sql = """
            INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        rows_inserted = 0
        for row in aggregated_rows:
            values = (
                row["trip_date"],
                row["trip_count"],
                row["total_fare"],
                None,               # total_revenue (not defined in transformation)
                None,               # avg_fare (not defined in transformation)
                None,               # avg_distance (not defined in transformation)
                row["avg_passengers"],
                None                # avg_duration_min (not defined in transformation)
            )
            cursor.execute(insert_sql, values)
            rows_inserted += 1

        logging.info("Rows inserted: %d", rows_inserted)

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