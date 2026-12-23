import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def _isolated_user_data_dir(tmp_path_factory):
    """Lookup files the tests write (pflib.userdata) go to a temporary PF_DATA_DIR, never to
    the real user data directory, unless the caller set PF_DATA_DIR."""
    if os.environ.get("PF_DATA_DIR"):
        yield
        return
    os.environ["PF_DATA_DIR"] = str(tmp_path_factory.mktemp("pf-user-data"))
    try:
        yield
    finally:
        os.environ.pop("PF_DATA_DIR", None)
