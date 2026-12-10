
from dotenv import load_dotenv
from database import get_db_connection

# Load environment variables from .env
load_dotenv()

try:
    connection = get_db_connection()

    if connection.is_connected():
        print("MySQL Database Connected Successfully!")

except Exception as e:
    print("Database Connection Failed!")
    print("Error:", e)

finally:
    if 'connection' in locals() and connection.is_connected():
        connection.close()
        print("Database Connection Closed.")
