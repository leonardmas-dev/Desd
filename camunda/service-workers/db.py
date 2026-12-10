import os
import mysql.connector
from dotenv import load_dotenv

# Loads DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD from the repo root .env
load_dotenv()

def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "brfn_db"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD"),
    )