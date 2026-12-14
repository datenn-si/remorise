"""Suite-wide environment.

Settings requires the LLM connection values (there are no
defaults), so tests that do not care how the connection is
configured get them from here.

Settings also reads the developer's own ``.env`` (the file is
resolved relative to the working directory), which would make
results depend on the machine the suite runs on. The class is
pointed at an empty file for the whole suite instead; the
recorded ``Settings().env_file`` path is unaffected.
"""

import os
import tempfile
from pathlib import Path

os.environ.setdefault("LLM_BASE_URL", "http://127.0.0.1:9931/v1")
os.environ.setdefault("LLM_API_KEY", "test-api-key")
os.environ.setdefault("LLM_MODEL", "test-model")
os.environ.setdefault("LLM_LOAD_WAIT_SECONDS", "0")
# Startup writes a version stamp in the data directory and may move
# databases. The suite must not do that in the developer's real folder.
os.environ["REMORISE_DATA_DIR"] = tempfile.mkdtemp(prefix="remorise-test-data-")

from app.config import Settings

_empty_env_file = Path(tempfile.mkstemp(prefix="remorise-test-env-")[1])
Settings.model_config["env_file"] = str(_empty_env_file)
