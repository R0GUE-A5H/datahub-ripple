import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from contextlib import closing

# Configuration
DB_PATH = Path("/app/nyc-taxi/nyc_taxi_pipeline.db")
SOURCE_TABLE = "staging_trips"
TARGET_TABLE = "mart_daily_summary"
TIMESTAMP_COLUMN = "trip_date"
MISSING_START = "2016-03-02"
MISSING_END = "2016-03-10"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def main() -> None:
    logging.info("Opening database at %s", DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        logging.info("Starting transaction")
        cursor.execute("BEGIN")

        # Delete existing rows in the gap range
        delete_sql = f"""
            DELETE FROM {TARGET_TABLE}
            WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
        """
        cursor.execute(delete_sql, (MISSING_START, MISSING_END))
        deleted_rows = cursor.rowcount
        logging.info("Rows deleted: %d", deleted_rows)

        # Aggregate source data for the missing dates
        agg_sql = f"""
            SELECT
                {TIMESTAMP_COLUMN} AS trip_date,
                COUNT(*) AS trip_count,
                SUM(CAST(fare_amount AS REAL)) AS total_fare,
                NULL AS total_revenue,
                NULL AS avg_fare,
                NULL AS avg_distance,
                AVG(CAST(passenger_count AS REAL)) AS avg_passengers,
                NULL AS avg_duration_min
            FROM {SOURCE_TABLE}
            WHERE {TIMESTAMP_COLUMN} BETWEEN ? AND ?
            GROUP BY {TIMESTAMP_COLUMN}
            ORDER BY {TIMESTAMP_COLUMN}
        """
        cursor.execute(agg_sql, (MISSING_START, MISSING_END))
        rows_to_insert = cursor.fetchall()
        logging.info("Rows to insert after aggregation: %d", len(rows_to_insert))

        # Insert recomputed rows into target table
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
        insert_params = [
            (
                row["trip_date"],
                row["trip_count"],
                row["total_fare"],
                row["total_revenue"],
                row["avg_fare"],
                row["avg_distance"],
                row["avg_passengers"],
                row["avg_duration_min"],
            )
            for row in rows_to_insert
        ]

        cursor.executemany(insert_sql, insert_params)
        logging.info("Rows inserted: %d", cursor.rowcount)

        # Commit transaction
        conn.commit()
        logging.info("Transaction committed successfully")
    except Exception as e:
        logging.exception("Error occurred, rolling back transaction")
        conn.rollback()
        raise
    finally:
        conn.close()
        logging.info("Database connection closed")


if __name__ == "__main__":
    main()