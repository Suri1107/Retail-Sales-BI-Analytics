import sys
from pathlib import Path
import pandas as pd

# Add the project root directory to Python path for seamless imports
project_dir = Path(__file__).resolve().parent.parent
if str(project_dir) not in sys.path:
    sys.path.insert(0, str(project_dir))

from src.data_loading import load_retail_data


def generate_quality_report(df: pd.DataFrame) -> dict:
    """
    Analyzes the dataset and prints a structured data quality assessment report.
    Identifies missing values, duplicates, cancellations, and numeric anomalies.
    """
    total_records = len(df)
    
    print("\n" + "=" * 50)
    print("        DATA QUALITY AUDIT REPORT")
    print("=" * 50)
    
    # 1. Total Volume
    print(f"\n1. TOTAL RECORDS: {total_records:,}")
    
    # 2. Missing Values Analysis
    print("\n2. MISSING VALUES PER COLUMN:")
    missing_series = df.isnull().sum()
    for col, count in missing_series.items():
        pct = (count / total_records) * 100
        print(f"   - {col:15s}: {count:7,} ({pct:6.2f}%)")
        
    # 3. Duplicate Records
    duplicates = df.duplicated().sum()
    dup_pct = (duplicates / total_records) * 100
    print(f"\n3. DUPLICATE ROWS: {duplicates:,} ({dup_pct:.2f}%)")
    
    # 4. Cancelled Invoices (Invoice numbers starting with 'C')
    # Converting to string first prevents errors with numerical invoice IDs
    cancelled_mask = df['InvoiceNo'].astype(str).str.upper().str.startswith('C')
    cancelled_records = cancelled_mask.sum()
    unique_cancelled_invoices = df.loc[cancelled_mask, 'InvoiceNo'].nunique()
    print(f"\n4. CANCELLED TRANSACTIONS:")
    print(f"   - Cancelled Records : {cancelled_records:,}")
    print(f"   - Unique Invoices   : {unique_cancelled_invoices:,}")
    
    # 5. Quantity Anomalies
    neg_quantity = (df['Quantity'] < 0).sum()
    zero_quantity = (df['Quantity'] == 0).sum()
    print(f"\n5. QUANTITY ANOMALIES:")
    print(f"   - Negative Quantity : {neg_quantity:,}")
    print(f"   - Zero Quantity     : {zero_quantity:,}")
    
    # 6. Price Anomalies
    neg_price = (df['UnitPrice'] < 0).sum()
    zero_price = (df['UnitPrice'] == 0).sum()
    print(f"\n6. UNIT PRICE ANOMALIES:")
    print(f"   - Negative Price    : {neg_price:,}")
    print(f"   - Zero Price        : {zero_price:,}")
    
    print("\n" + "=" * 50)
    print("        END OF QUALITY REPORT")
    print("=" * 50 + "\n")
    
    # Return dictionary of summary metrics for programmatic use in downstream pipelines
    return {
        "total_records": total_records,
        "missing_values": missing_series.to_dict(),
        "duplicates": int(duplicates),
        "cancelled_records": int(cancelled_records),
        "unique_cancelled_invoices": int(unique_cancelled_invoices),
        "negative_quantity": int(neg_quantity),
        "zero_quantity": int(zero_quantity),
        "negative_price": int(neg_price),
        "zero_price": int(zero_price),
    }


if __name__ == "__main__":
    # Load the raw dataset using the reusable loader from Step 6
    df = load_retail_data()
    
    # Generate the quality audit report
    report = generate_quality_report(df)

