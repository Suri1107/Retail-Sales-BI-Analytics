import sys
from pathlib import Path
import pandas as pd

# Add the project root directory to Python path for seamless imports
project_dir = Path(__file__).resolve().parent.parent
if str(project_dir) not in sys.path:
    sys.path.insert(0, str(project_dir))

from src.data_loading import load_retail_data


def clean_retail_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cleans and enriches the raw retail dataset based on our quality audit findings:
    1. Removes duplicate records.
    2. Strips whitespace and standardizes text fields.
    3. Filters out administrative and non-commercial transactions (UnitPrice <= 0).
    4. Flags cancelled orders (returns) while preserving them for analysis.
    5. Formats CustomerID as a clean integer while preserving guest checkouts.
    6. Engineers business metrics: TotalAmount, Year, Month, YearMonth, DayOfWeek, Hour.
    """
    initial_rows = len(df)
    print("\n" + "=" * 50)
    print("        STARTING DATA CLEANING PIPELINE")
    print("=" * 50)
    print(f"Initial raw record count: {initial_rows:,}")

    # Step 1: Remove duplicate rows
    df_cleaned = df.drop_duplicates().copy()
    duplicates_removed = initial_rows - len(df_cleaned)
    print(f"✓ Removed duplicates: {duplicates_removed:,} rows dropped")

    # Step 2: Clean and standardize text columns
    df_cleaned['Description'] = df_cleaned['Description'].astype(str).str.strip().str.upper()
    df_cleaned['StockCode'] = df_cleaned['StockCode'].astype(str).str.strip()
    print("✓ Standardized Description and StockCode whitespace/casing")

    # Step 3: Remove non-commercial records (UnitPrice <= 0)
    # Evidence from audit: UnitPrice <= 0 consists of bad debt adjustments and warehouse write-offs
    # (damaged, lost stock), which also accounts for 100% of missing descriptions.
    before_price_filter = len(df_cleaned)
    df_cleaned = df_cleaned[df_cleaned['UnitPrice'] > 0].copy()
    non_commercial_removed = before_price_filter - len(df_cleaned)
    print(f"✓ Filtered non-commercial records (UnitPrice <= 0): {non_commercial_removed:,} rows dropped")

    # Step 4: Flag cancelled transactions (returns)
    df_cleaned['IsCancelled'] = df_cleaned['InvoiceNo'].astype(str).str.upper().str.startswith('C')
    cancelled_count = df_cleaned['IsCancelled'].sum()
    print(f"✓ Flagged {cancelled_count:,} cancelled transactions (returns preserved)")

    # Step 5: Format CustomerID
    # In Pandas, columns with missing values become float (e.g., 17850.0).
    # Using 'Int64' (nullable integer) preserves genuine integers without losing guest checkouts (NaN).
    df_cleaned['CustomerID'] = df_cleaned['CustomerID'].astype('Int64')
    guest_checkouts = df_cleaned['CustomerID'].isnull().sum()
    print(f"✓ Formatted CustomerID as Int64 ({guest_checkouts:,} guest checkouts retained)")

    # Step 6: Feature Engineering (Date and Financial Metrics)
    df_cleaned['InvoiceDate'] = pd.to_datetime(df_cleaned['InvoiceDate'])
    df_cleaned['TotalAmount'] = (df_cleaned['Quantity'] * df_cleaned['UnitPrice']).round(2)
    df_cleaned['Year'] = df_cleaned['InvoiceDate'].dt.year
    df_cleaned['Month'] = df_cleaned['InvoiceDate'].dt.month
    df_cleaned['YearMonth'] = df_cleaned['InvoiceDate'].dt.strftime('%Y-%m')
    df_cleaned['DayOfWeek'] = df_cleaned['InvoiceDate'].dt.day_name()
    df_cleaned['Hour'] = df_cleaned['InvoiceDate'].dt.hour
    print("✓ Engineered features: TotalAmount, Year, Month, YearMonth, DayOfWeek, Hour")

    final_rows = len(df_cleaned)
    retention_pct = (final_rows / initial_rows) * 100
    print("\n" + "=" * 50)
    print("        CLEANING SUMMARY")
    print("=" * 50)
    print(f"Final cleaned records : {final_rows:,}")
    print(f"Data retention rate   : {retention_pct:.2f}%")
    print("=" * 50 + "\n")

    return df_cleaned


def save_cleaned_data(df: pd.DataFrame, output_filename: str = "online_retail_cleaned.csv") -> Path:
    """
    Saves the cleaned DataFrame into data/processed/ directory.
    """
    project_dir = Path(__file__).resolve().parent.parent
    processed_dir = project_dir / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    
    output_path = processed_dir / output_filename
    print(f"Saving cleaned dataset to: {output_path} ...")
    
    # Save as CSV (index=False prevents adding an unnecessary auto-increment column)
    df.to_csv(output_path, index=False)
    print("✓ Dataset successfully saved!")
    return output_path


if __name__ == "__main__":
    # 1. Load raw data
    raw_df = load_retail_data()

    # 2. Clean data
    cleaned_df = clean_retail_data(raw_df)

    # 3. Save cleaned data
    save_cleaned_data(cleaned_df)

