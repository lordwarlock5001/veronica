"""Print a signed access token for local testing.

    python scripts/dev_token.py user_001            # regular user
    python scripts/dev_token.py admin_1 --admin     # admin

In production, tokens come from Veronica's auth service and must be signed with the same
secret (config.json -> auth.jwt_secret)."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import create_access_token  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("user_id")
parser.add_argument("--admin", action="store_true")
parser.add_argument("--expires-in", type=int, default=3600)
args = parser.parse_args()
print(create_access_token(args.user_id, ["admin"] if args.admin else None, args.expires_in))
