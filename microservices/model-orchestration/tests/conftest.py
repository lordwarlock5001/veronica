import json
import os
import tempfile
import uuid

# Point the service at a test config before any app module is imported.
_config = {
    "mongodb": {
        "uri": os.getenv("MONGO_TEST_URI", "mongodb://127.0.0.1:27017"),
        "database": f"veronica_models_test_{uuid.uuid4().hex[:8]}",
    },
    "auth": {"jwt_secret": "test-secret-that-is-at-least-32-characters-long"},
    "credentials": {"allowed_env_vars": ["TEST_PROVIDER_KEY"]},
    "inference": {
        "stream_first_token_timeout_seconds": 2,
        "stream_idle_timeout_seconds": 1,
        "keepalive_interval_seconds": 0.2,
        "health_check_timeout_seconds": 2,
    },
}
_path = os.path.join(tempfile.mkdtemp(), "config.test.json")
with open(_path, "w") as f:
    json.dump(_config, f)
os.environ["MODEL_ORCHESTRATION_CONFIG_PATH"] = _path

from app.factories import default_registry  # noqa: E402
from tests.fixtures.fake_provider import FakeFactory  # noqa: E402

default_registry.register(FakeFactory)
