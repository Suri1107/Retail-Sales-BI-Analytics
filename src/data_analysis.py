import sys
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

# Add project root to sys.path
project_dir = Path(__file__).resolve().parent.parent
if str(project_dir) not in sys.path:
    sys.path.insert(0, str(project_dir))


def load_cleaned_data() -> pd.DataFrame:
    """
    Loads the processed CSV dataset with appropriate data types.
    """
    file_path = project_dir / "data" / "processed" / "online_retail_cleaned.csv"
    if not file_path.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at {file_path}. Please run src/data_cleaning.py first."
        )
    
    print(f"Loading cleaned dataset from {file_path.name}...")
    df = pd.read_csv(
        file_path,
        dtype={"CustomerID": "Int64"},
        parse_dates=["InvoiceDate"]
    )
    print(f"✓ Loaded {len(df):,} records successfully.\n")
    return df


def calculate_business_kpis(df: pd.DataFrame) -> dict:
    """
    Computes executive-level retail KPIs:
    - Gross Revenue, Return Value, Net Revenue
    - Total Orders, Completed Orders, Cancelled Orders
    - Unique Customers vs Guest Checkouts
    - Average Order Value (AOV)
    """
    print("=" * 55)
    print("              EXECUTIVE BUSINESS KPIS")
    print("=" * 55)

    # 1. Revenue metrics
    gross_sales = df[~df['IsCancelled']]['TotalAmount'].sum()
    returns_value = abs(df[df['IsCancelled']]['TotalAmount'].sum())
    net_sales = df['TotalAmount'].sum()

    # 2. Order metrics
    total_invoices = df['InvoiceNo'].nunique()
    completed_invoices = df[~df['IsCancelled']]['InvoiceNo'].nunique()
    cancelled_invoices = df[df['IsCancelled']]['InvoiceNo'].nunique()
    cancellation_rate = (cancelled_invoices / total_invoices) * 100

    # 3. Customer metrics
    registered_customers = df['CustomerID'].dropna().nunique()
    guest_transactions = df['CustomerID'].isnull().sum()
    guest_pct = (guest_transactions / len(df)) * 100

    # 4. Average Order Value (AOV) on completed orders
    completed_df = df[~df['IsCancelled']]
    order_totals = completed_df.groupby('InvoiceNo')['TotalAmount'].sum()
    aov = order_totals.mean()

    print(f"Gross Revenue        : £{gross_sales:,.2f}")
    print(f"Refunds / Returns    : £{returns_value:,.2f}")
    print(f"Net Revenue          : £{net_sales:,.2f}")
    print("-" * 55)
    print(f"Total Invoices       : {total_invoices:,}")
    print(f"Completed Invoices   : {completed_invoices:,}")
    print(f"Cancelled Invoices   : {cancelled_invoices:,} ({cancellation_rate:.2f}%)")
    print(f"Average Order Value  : £{aov:,.2f}")
    print("-" * 55)
    print(f"Unique Customers     : {registered_customers:,}")
    print(f"Guest Transactions   : {guest_transactions:,} ({guest_pct:.2f}% of rows)")
    print("=" * 55 + "\n")

    return {
        "gross_sales": gross_sales,
        "net_sales": net_sales,
        "aov": aov,
        "total_invoices": total_invoices,
    }


def generate_visualizations(df: pd.DataFrame):
    """
    Generates and saves publication-quality business charts into reports/figures/.
    """
    figures_dir = project_dir / "reports" / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    print("Generating visualizations...")

    # Filter to valid sales for product and geographic performance
    valid_sales = df[~df['IsCancelled']]

    # -------------------------------------------------------------
    # Chart 1: Monthly Net Revenue Trend (Seasonality)
    # -------------------------------------------------------------
    monthly_revenue = df.groupby('YearMonth')['TotalAmount'].sum()

    plt.figure(figsize=(10, 5))
    monthly_revenue.plot(kind='line', marker='o', color='#1f77b4', linewidth=2.5, markersize=6)
    plt.title('Monthly Net Revenue Trend (2010 - 2011)', fontsize=14, fontweight='bold', pad=15)
    plt.xlabel('Year-Month', fontsize=11)
    plt.ylabel('Net Revenue (£)', fontsize=11)
    plt.grid(True, linestyle='--', alpha=0.5)
    plt.xticks(rotation=45)
    plt.tight_layout()
    chart1_path = figures_dir / "monthly_sales_trend.png"
    plt.savefig(chart1_path, dpi=300)
    plt.close()
    print(f"✓ Saved: {chart1_path.name}")

    # -------------------------------------------------------------
    # Chart 2: Top 10 Best-Selling Products by Revenue
    # -------------------------------------------------------------
    top_products = (
        valid_sales.groupby('Description')['TotalAmount']
        .sum()
        .sort_values(ascending=True)
        .tail(10)
    )

    plt.figure(figsize=(10, 6))
    top_products.plot(kind='barh', color='#2ca02c')
    plt.title('Top 10 Products by Total Sales Revenue', fontsize=14, fontweight='bold', pad=15)
    plt.xlabel('Total Revenue (£)', fontsize=11)
    plt.ylabel('Product Description', fontsize=11)
    plt.grid(axis='x', linestyle='--', alpha=0.5)
    plt.tight_layout()
    chart2_path = figures_dir / "top_10_products.png"
    plt.savefig(chart2_path, dpi=300)
    plt.close()
    print(f"✓ Saved: {chart2_path.name}")

    # -------------------------------------------------------------
    # Chart 3: Top 10 Countries by Revenue (Excluding UK)
    # Note: UK accounts for ~85%+ of sales; visualizing top non-UK shows international expansion
    # -------------------------------------------------------------
    top_intl_countries = (
        valid_sales[valid_sales['Country'] != 'United Kingdom']
        .groupby('Country')['TotalAmount']
        .sum()
        .sort_values(ascending=True)
        .tail(10)
    )

    plt.figure(figsize=(10, 6))
    top_intl_countries.plot(kind='barh', color='#ff7f0e')
    plt.title('Top 10 International Markets by Sales (Excl. UK)', fontsize=14, fontweight='bold', pad=15)
    plt.xlabel('Total Revenue (£)', fontsize=11)
    plt.ylabel('Country', fontsize=11)
    plt.grid(axis='x', linestyle='--', alpha=0.5)
    plt.tight_layout()
    chart3_path = figures_dir / "top_international_markets.png"
    plt.savefig(chart3_path, dpi=300)
    plt.close()
    print(f"✓ Saved: {chart3_path.name}")

    # -------------------------------------------------------------
    # Chart 4: Sales by Hour of Day (Shopping Patterns)
    # -------------------------------------------------------------
    hourly_sales = valid_sales.groupby('Hour')['TotalAmount'].sum()

    plt.figure(figsize=(10, 5))
    hourly_sales.plot(kind='bar', color='#9467bd', edgecolor='black', alpha=0.85)
    plt.title('Sales Volume by Hour of Day (Peak Shopping Hours)', fontsize=14, fontweight='bold', pad=15)
    plt.xlabel('Hour of Day (24-hour clock)', fontsize=11)
    plt.ylabel('Total Sales (£)', fontsize=11)
    plt.xticks(rotation=0)
    plt.grid(axis='y', linestyle='--', alpha=0.5)
    plt.tight_layout()
    chart4_path = figures_dir / "hourly_sales_pattern.png"
    plt.savefig(chart4_path, dpi=300)
    plt.close()
    print(f"✓ Saved: {chart4_path.name}")

    print("\nAll 4 figures saved successfully into reports/figures/!\n")


if __name__ == "__main__":
    df = load_cleaned_data()
    kpis = calculate_business_kpis(df)
    generate_visualizations(df)

