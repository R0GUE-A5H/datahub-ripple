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

DB_PATH = Path("nyc-taxi/nyc_taxi_pipeline.db")
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

def main() -> None:
    logger = logging.getLogger(__name__)
    logger.info("Opening database at %s", DB_PATH)

    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        logger.info("Database connection established")

        # Start transaction
        conn.execute("BEGIN")
        logger.info("Transaction started")

        # Delete existing rows in the missing date range
        delete_sql = """
            DELETE FROM mart_daily_summary
            WHERE trip_date BETWEEN ? AND ?
        """
        cur_del = conn.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cur_del.rowcount
        logger.info("Rows deleted from mart_daily_summary: %d", deleted_rows)

        # Aggregate data from staging_trips for the missing dates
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
        cur_agg = conn.execute(agg_sql, (MISSING_START, MISSING_END))
        rows = cur_agg.fetchall()
        logger.info("Aggregated rows to insert: %d", len(rows))

        # Prepare insert statement with all target columns
        insert_sql = """
            INSERT INTO mart_daily_summary
                (trip_date, trip_count, total_fare, total_revenue,
                 avg_fare, avg_distance, avg_passengers, avg_duration_min)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """

        inserted_count = 0
        for row in rows:
            trip_date = row["trip_date"]
            trip_count = row["trip_count"]
            total_fare = row["total_fare"]
            avg_passengers = row["avg_passengers"]

            # Columns not defined by the transformation logic are set to NULL
            params = (
                trip_date,
                trip_count,
                total_fare,
                None,          # total_revenue
                None,          # avg_fare
                None,          # avg_distance
                avg_passengers,
                None           # avg_duration_min
            )
            conn.execute(insert_sql, params)
            inserted_count += 1

        logger.info("Rows inserted into mart_daily_summary: %d", inserted_count)

        # Commit transaction
        conn.commit()
        logger.info("Commit successful")
    except Exception as e:
        if conn:
            conn.rollback()
            logger.exception("Exception occurred, transaction rolled back")
        else:
            logger.exception("Exception occurred before database connection was established")
        raise
    finally:
        if conn:
            conn.close()
            logger.info("Database connection closed")

if __name__ == "__main__":
    main()