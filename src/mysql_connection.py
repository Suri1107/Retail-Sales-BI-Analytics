import os
import getpass
import mysql.connector
from mysql.connector import Error


def create_connection(
    host: str = "localhost",
    port: int = 3306,
    user: str = "root",
    password: str = None,
    database: str = "retail_sales_db"
):
    """
    Establishes and returns an active connection to the MySQL server.
    
    Security:
    - Checks the MYSQL_PASSWORD environment variable first.
    - If not set, securely prompts the user using getpass (hidden input, not printed).
    - Never hardcodes or logs passwords.
    """
    # 1. Retrieve password securely
    if password is None:
        password = os.getenv("MYSQL_PASSWORD")
        if not password:
            password = getpass.getpass(f"Enter MySQL password for user '{user}': ")

    connection = None

    try:
        # 2. Attempt connection directly to the target database
        connection = mysql.connector.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database
        )

        if connection.is_connected():
            server_info = connection.server_info
            print(f"✓ Successfully connected to MySQL Server (v{server_info})")
            print(f"✓ Active database: '{database}'")
            return connection

    except Error as err:
        # Error Code 1049: Unknown database (database has not been created yet)
        if err.errno == 1049:
            print(f"! Database '{database}' does not exist yet. Creating it...")
            try:
                # Connect to MySQL server without specifying database to create it
                server_conn = mysql.connector.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password
                )
                cursor = server_conn.cursor()
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{database}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                )
                cursor.close()
                server_conn.close()
                print(f"✓ Database '{database}' created successfully.")

                # Reconnect to the newly created database
                connection = mysql.connector.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    database=database
                )
                if connection.is_connected():
                    print(f"✓ Successfully connected to '{database}'")
                    return connection

            except Error as create_err:
                print(f"✗ Failed to create database: {create_err}")
                return None
        else:
            print(f"✗ MySQL Connection Error: {err}")
            return None


if __name__ == "__main__":
    print("=" * 50)
    print("      TESTING MYSQL DATABASE CONNECTION")
    print("=" * 50)

    # Establish connection
    conn = create_connection()

    # Verify and close safely
    if conn and conn.is_connected():
        print("✓ Connection test PASSED!")
        conn.close()
        print("✓ Connection closed safely.")
    else:
        print("✗ Connection test FAILED. Please verify your credentials and MySQL status.")
    
    print("=" * 50)

