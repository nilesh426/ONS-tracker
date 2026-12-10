
import os
from pathlib import Path
import mysql.connector

BASE_DIR = Path(__file__).resolve().parent


def get_db_connection():

    db_mode = os.environ.get("DB_MODE", "local").lower()

    # Online database: TiDB Cloud
    if db_mode == "tidb":

        connection = mysql.connector.connect(
            host=os.environ["TIDB_HOST"],
            port=int(os.environ.get("TIDB_PORT", "4000")),
            user=os.environ["TIDB_USER"],
            password=os.environ["TIDB_PASSWORD"],
            database=os.environ.get(
                "TIDB_DATABASE", "om_namah_shivay"
            ),
            ssl_ca=str(BASE_DIR / "certs" / "ca.pem"),
            ssl_verify_cert=True,
            ssl_verify_identity=True
        )

    # Local database: MySQL
    else:

        connection = mysql.connector.connect(
            host=os.environ.get("DB_HOST", "localhost"),
            user=os.environ.get("DB_USER", "root"),
            password=os.environ.get("DB_PASSWORD", ""),
            database=os.environ.get(
                "DB_NAME", "om_namah_shivay"
            ),
            port=int(os.environ.get("DB_PORT", "3306"))
        )

    return connection
