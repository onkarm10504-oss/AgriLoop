import os
from functools import lru_cache
from pymongo import MongoClient
from pymongo.errors import PyMongoError


@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    return MongoClient(uri, serverSelectionTimeoutMS=3000)


def get_db():
    db_name = os.getenv("MONGO_DB_NAME", "agriloop_db")
    return get_client()[db_name]


def check_mongo_connection() -> tuple[bool, str]:
    try:
        get_client().admin.command("ping")
        return True, f"Connected to MongoDB ({os.getenv('MONGO_DB_NAME', 'agriloop_db')})"
    except PyMongoError as exc:
        return False, f"MongoDB connection failed: {exc}"