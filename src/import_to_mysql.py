import sys
from pathlib import Path
import math
from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
from mysql.connector import Error

# Add project root to sys.path for clean module imports
project_dir = Path(__file__).resolve().parent.parent
if str(project_dir) not in sys.path:
    sys.path.insert(0, str(project_dir))

from src.mysql_connection import create_connection


def import_raw_retail_data(batch_size: int = 5000):
    """
    Imports the raw Excel dataset directly into MySQL retail_transactions table:
    - Reads data/raw/Online Retail.xlsx preserving 100% of original rows.
    - Converts NaN/NaT to Python None for clean SQL NULL insertion.
    - Uses cursor.executemany() with 5,000-row batching.
    - Uses a single database transaction (commit on complete success, rollback on error).
    - Checks that the table is empty before beginning.
    """
    file_path = project_dir / "data" / "raw" / "Online Retail.xlsx"

    # Step 1: Check dataset file presence
    if not file_path.exists():
        print(f"✗ File not found: {file_path}")
        return

    # Step 2: Establish database connection
    conn = create_connection(database="retail_sales_db")
    if not conn or not conn.is_connected():
        print("✗ Connection to MySQL database 'retail_sales_db' failed.")
        return

    cursor = None

    try:
        cursor = conn.cursor()

        # Step 3: Verify target table is currently empty
        print("\nChecking target table 'retail_transactions' status...")
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        existing_records = cursor.fetchone()[0]

        if existing_records > 0:
            print(f"⚠️ Target table 'retail_transactions' already contains {existing_records:,} records.")
            print("Import aborted to prevent duplicate records. The table must be empty for this operation.")
            return

        print("✓ Target table 'retail_transactions' is verified empty. Safe to proceed.")

        # Step 4: Load raw Excel data into Pandas
        print(f"\nReading Excel dataset from: {file_path} ...")
        print("(Reading 541,000+ rows from Excel may take 15-25 seconds)")
        df = pd.read_excel(file_path)
        total_rows = len(df)
        print(f"✓ Loaded {total_rows:,} raw rows from Excel into memory.")

        # Step 5: Convert DataFrame rows into database-ready tuples
        print("\nPreparing database records (formatting types and converting NaNs to SQL NULL)...")
        records = []
        for row in df.itertuples(index=False):
            # 1. InvoiceNo (string or None)
            inv_no = str(row.InvoiceNo) if pd.notnull(row.InvoiceNo) else None

            # 2. StockCode (string or None)
            stock_code = str(row.StockCode) if pd.notnull(row.StockCode) else None

            # 3. Description (string or None for missing descriptions)
            description = str(row.Description) if pd.notnull(row.Description) else None

            # 4. Quantity (integer or None)
            quantity = int(row.Quantity) if pd.notnull(row.Quantity) else None

            # 5. InvoiceDate (native datetime or None)
            if pd.notnull(row.InvoiceDate):
                invoice_date = (
                    row.InvoiceDate.to_pydatetime()
                    if hasattr(row.InvoiceDate, "to_pydatetime")
                    else pd.to_datetime(row.InvoiceDate).to_pydatetime()
                )
            else:
                invoice_date = None

            # 6. UnitPrice (Decimal with ROUND_HALF_UP suitable for MySQL DECIMAL(10,2))
            unit_price = Decimal(str(row.UnitPrice)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if pd.notnull(row.UnitPrice) else None

            # 7. CustomerID (clean integer without decimals or None for guest checkouts)
            customer_id = int(row.CustomerID) if pd.notnull(row.CustomerID) else None

            # 8. Country (string or None)
            country = str(row.Country) if pd.notnull(row.Country) else None

            records.append((
                inv_no,
                stock_code,
                description,
                quantity,
                invoice_date,
                unit_price,
                customer_id,
                country
            ))

        print(f"✓ Prepared {len(records):,} records for batch insertion.")

        # Step 6: Parameterized SQL Insert Query
        insert_query = """
            INSERT INTO retail_transactions (
                invoice_no,
                stock_code,
                description,
                quantity,
                invoice_date,
                unit_price,
                customer_id,
                country
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
        """

        # Step 7: Batch insertion with single transaction safety
        print("\n" + "=" * 55)
        print("        STARTING MYSQL BATCH INGESTION")
        print("=" * 55)

        total_batches = math.ceil(total_rows / batch_size)
        inserted_count = 0

        # Ensure autocommit is disabled for atomic transaction control
        conn.autocommit = False

        for batch_idx in range(total_batches):
            start_i = batch_idx * batch_size
            end_i = min(start_i + batch_size, total_rows)
            batch = records[start_i:end_i]

            cursor.executemany(insert_query, batch)
            inserted_count += len(batch)

            progress_pct = (inserted_count / total_rows) * 100
            print(f"Batch {batch_idx + 1:3d}/{total_batches}: Inserted rows {start_i + 1:7,} to {end_i:7,} ({progress_pct:5.1f}%)")

        # Step 8: Commit the transaction only after ALL batches succeed
        print("\nAll batches inserted into transaction buffer. Committing transaction to MySQL...")
        conn.commit()
        print("✓ Transaction successfully committed!")

        # Step 9: Final database verification
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        verified_count = cursor.fetchone()[0]

        print("\n" + "=" * 55)
        print("             INGESTION VERIFICATION")
        print("=" * 55)
        print(f"Source Excel Rows    : {total_rows:,}")
        print(f"MySQL Verified Count : {verified_count:,}")

        if verified_count == total_rows:
            print("✓ SUCCESS: 100% of rows accurately verified in MySQL!")
        else:
            print(f"⚠️ Warning: Count mismatch! (Difference: {total_rows - verified_count:,})")
        print("=" * 55 + "\n")

    except (Error, Exception) as err:
        # If any error occurs, roll back the transaction so no partial data is left
        if conn and conn.is_connected():
            print("\n✗ Error encountered during ingestion! Rolling back transaction...")
            conn.rollback()
            print("✓ Transaction rolled back successfully. Database returned to clean state.")
        print(f"Error details: {err}")

    finally:
        # Step 10: Safely close cursor and database connection
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
            print("✓ MySQL connection closed safely.")


if __name__ == "__main__":
    import_raw_retail_data(batch_size=5000)

