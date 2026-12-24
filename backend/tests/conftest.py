"""Tests run on a throw-away database and synthetic documents. No competition data is used except the policy wordings."""
import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="starr-test-"))
os.environ.update({
    "STARR_ENV": "test", "STARR_DATABASE_URL": os.environ.get("STARR_TEST_DATABASE_URL") or f"sqlite:///{(_tmp / 't.db').as_posix()}", "STARR_DATA_DIR": str(_tmp / "data"),
    "STARR_SECRET_KEY": "test-key", "STARR_BOOTSTRAP_USERS": "tester:test-password-1:officer,boss:test-password-2:supervisor", "STARR_DEMO_LOGIN": "demo:demo-pass",
    "STARR_SOAP_URL": "http://127.0.0.1:9/core", "STARR_SOAP_USERNAME": "u", "STARR_SOAP_PASSWORD": "p",
    "STARR_EVAL_ALLOW_PRIVATE_HOSTS": "true", "STARR_LLM_BASE_URL": "", "STARR_LLM_MODEL": "",
})

import pytest  # noqa: E402

from app.core.config import get_settings  # noqa: E402

if not (get_settings().policy_dir / "smart_policy_wording.pdf").exists():
    pytest.exit("Policy wordings not found in dataset/policies; see README", 1)
