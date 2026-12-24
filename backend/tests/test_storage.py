"""Restart safety of the hosted demo: deploy/huggingface/start.py."""
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "huggingface" / "start.py"


def make_db(p: Path, claims: int, audit=1):
    d = sqlite3.connect(p)
    d.executescript("CREATE TABLE claims(id, status, source); CREATE TABLE audit_events(id INTEGER); CREATE TABLE soap_events(id); CREATE TABLE jobs(state);")
    d.executemany("INSERT INTO claims VALUES(?, 'ready', 'dataset')", [(str(i),) for i in range(claims)])
    d.execute("INSERT INTO audit_events VALUES(?)", (audit,))
    d.commit()
    d.close()


@pytest.fixture
def st(tmp_path, monkeypatch):
    for k, n in (("STARR_STORE", "store"), ("STARR_DATA_DIR", "data"), ("STARR_DATASET_DIR", "dataset")):
        (tmp_path / n).mkdir()
        monkeypatch.setenv(k, str(tmp_path / n))
    store = tmp_path / "store"
    for d in ("seed", "files/aa", "dataset/policies"):
        (store / d).mkdir(parents=True)
    (store / "files/aa/x.pdf").write_bytes(b"x")
    make_db(store / "seed/starr.db", 60)
    spec = importlib.util.spec_from_file_location("start", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def wipe(m):
    """What a restart does to the disk."""
    import shutil
    for d in (m.DATA, m.DATASET):
        shutil.rmtree(d)
        d.mkdir()


def add(m, cid):
    d = sqlite3.connect(m.DB)
    d.execute("INSERT INTO claims VALUES(?, 'ready', 'upload')", (cid,))
    d.commit()
    d.close()


def test_first_start_uses_the_upload_and_later_starts_the_newest_copy(st):
    assert st.restore() == 60 and (st.DATA / "files/aa/x.pdf").exists() and (st.DATASET / "policies").is_dir()
    add(st, "new")
    (st.DATA / "files/bb").mkdir()
    (st.DATA / "files/bb/y.pdf").write_bytes(b"y")
    st.save()
    wipe(st)
    assert st.restore() == 61 and (st.DATA / "files/bb/y.pdf").read_bytes() == b"y"


def test_damaged_or_half_written_copy_falls_back_to_the_one_before(st):
    st.restore()
    for c in ("one", "two"):
        add(st, c)
        st.save()
    newest = max(st.SAVED.glob("slot-*.json"), key=lambda p: json.loads(p.read_text())["seq"])
    db = st.SAVED / json.loads(newest.read_text())["file"]
    db.write_bytes(db.read_bytes()[:5000])
    wipe(st)
    assert st.restore() == 61
    for f in st.SAVED.iterdir():
        f.write_bytes(b"broken")
    wipe(st)
    assert st.restore() == 60


def test_refuses_to_start_without_storage_or_with_too_few_claims(st):
    (st.STORE / "seed/starr.db").unlink()
    make_db(st.STORE / "seed/starr.db", 5)
    with pytest.raises(SystemExit):
        st.restore()
    (st.STORE / "dataset/policies").rmdir()
    with pytest.raises(SystemExit):
        st.restore()
