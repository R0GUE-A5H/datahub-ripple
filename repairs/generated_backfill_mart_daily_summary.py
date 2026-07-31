import sqlite3
import logging
import sys

# Configuration
DB_PATH = "nyc-taxi/nyc_taxi_pipeline.db"
MISSING_START_DATE = "2016-03-02"
MISSING_END_DATE = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout,
)

def main():
    conn = None
    try:
        logging.info("Opening database: %s", DB_PATH)
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        logging.info("Transaction started")
        cursor.execute("BEGIN")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START_DATE, MISSING_END_DATE))
        rows_deleted = cursor.rowcount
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
        cursor.execute(agg_sql, (MISSING_START_DATE, MISSING_END_DATE))
        aggregated_rows = cursor.fetchall()

        # Prepare insert statement with all target columns
        insert_sql = """
            INSERT INTO mart_daily_summary (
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

        cursor.executemany(insert_sql, rows_to_insert)
        logging.info("Rows inserted: %d", len(rows_to_insert))

        conn.commit()
        logging.info("Commit successful")
    except Exception as e:
        if conn:
            conn.rollback()
            logging.error("Rollback due to error: %s", e)
        raise
    finally:
        if conn:
            conn.close()
            logging.info("Database closed")

if __name__ == "__main__":
    main()