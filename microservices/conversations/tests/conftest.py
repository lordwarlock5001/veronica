import json
import os
import tempfile
from datetime import UTC, datetime, timedelta

SECRET = "test-secret-that-is-at-least-32-characters-long"
_path = os.path.join(tempfile.mkdtemp(), "config.test.json")
with open(_path, "w") as f:
    json.dump({
        "mongodb": {"uri": "mongodb://unused", "database": "unused"},
        "auth": {"jwt_secret": SECRET},
        "limits": {"max_conversations_per_user": 3, "max_messages_per_conversation": 4},
    }, f)
os.environ["CONVERSATIONS_CONFIG_PATH"] = _path

import httpx2  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402

from app.api.routes.conversations import get_repository  # noqa: E402
from app.main import create_app  # noqa: E402


def token(user_id: str, admin: bool = False, type_: str = "access") -> dict:
    claims = {"sub": user_id, "type": type_, "role": ["admin"] if admin else ["user"],
              "exp": datetime.now(UTC) + timedelta(minutes=5)}
    return {"Authorization": f"Bearer {jwt.encode(claims, SECRET, algorithm='HS256')}"}


class FakeRepository:
    """In-memory stand-in with the same user scoping as the MongoDB repository."""

    def __init__(self) -> None:
        self.docs: dict[tuple[str, str], dict] = {}

    async def list(self, user_id, skip, limit):
        mine = sorted((d for (u, _), d in self.docs.items() if u == user_id), key=lambda d: -d["updatedAt"])
        return mine[skip: skip + limit], len(mine)

    async def get(self, user_id, cid):
        return self.docs.get((user_id, cid))

    async def exists(self, user_id, cid):
        return (user_id, cid) in self.docs

    async def count(self, user_id):
        return sum(1 for (u, _) in self.docs if u == user_id)

    async def upsert(self, user_id, cid, data):
        self.docs[(user_id, cid)] = data
        return data

    async def delete(self, user_id, cid):
        return self.docs.pop((user_id, cid), None) is not None

    async def delete_all(self, user_id):
        for key in [k for k in self.docs if k[0] == user_id]:
            del self.docs[key]


@pytest.fixture
async def client():
    app = create_app()
    repo = FakeRepository()
    app.dependency_overrides[get_repository] = lambda: repo
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://conv") as c:
        c.repo = repo
        yield c


def chat(title="Hello", n=2, updated=1000):
    return {
        "title": title, "createdAt": 1, "updatedAt": updated,
        "messages": [{"id": f"m{i}", "role": "user" if i % 2 == 0 else "assistant", "content": f"text {i}",
                      "status": "done", "modelId": "ollama-local", "modelName": "Llama", "modelRef": "llama3:8b",
                      "source": "api", "createdAt": 5} for i in range(n)],
    }
