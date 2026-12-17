import os

DATABASE_URL = os.environ["DATABASE_URL"]
PORT = int(os.environ.get("APP_PORT", "8000"))
