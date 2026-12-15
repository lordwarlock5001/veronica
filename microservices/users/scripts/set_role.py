"""Set a user's role directly in MongoDB. Use it to create the first admin:

    python scripts/set_role.py someone@example.com admin
"""

import argparse
import sys
from pathlib import Path

from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.database import USERS_COLLECTION  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("email")
parser.add_argument("role", choices=["user", "admin"])
args = parser.parse_args()

cfg = get_settings().mongodb
client = MongoClient(
    cfg.uri, username=cfg.username or None, password=cfg.password or None, authSource=cfg.auth_source
)
result = client[cfg.database][USERS_COLLECTION].update_one(
    {"email": args.email.lower()}, {"$set": {"role": args.role}}
)
print("updated" if result.matched_count else "no user with that email")
