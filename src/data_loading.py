
import pandas as pd
from pathlib import Path


def load_retail_data():

    # Locate the project directory
    project_dir = Path(__file__).resolve().parent.parent

    # Define the dataset path
    file_path = project_dir / "data" / "raw" / "Online Retail.xlsx"

    # Check whether the dataset exists
    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {file_path}"
        )

    # Load Excel dataset
    df = pd.read_excel(file_path)

    # Display dataset information
    print("Dataset loaded successfully!")
    print("Total records:", len(df))
    print("Total columns:", len(df.columns))

    print("\nColumn names:")
    print(df.columns.tolist())

    return df


if __name__ == "__main__":

    df = load_retail_data()

    print("\nFirst five records:")
    print(df.head())

    print("\nDataset information:")
    print(df.info())
