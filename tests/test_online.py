"""The data of the online version: packing, downloading, and the daily limit."""

import sqlite3
import subprocess
from datetime import date

import httpx
import pytest
from pydantic import SecretStr
from qdrant_client import QdrantClient, models

from study_advisor import config, online
from study_advisor.app import budget
from study_advisor.rag import index


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A small database and a small Qdrant, so that the real data is never touched."""
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(config, "VECTORS", tmp_path / "data" / "vectors")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "advisor.sqlite")
    with sqlite3.connect(config.DB_PATH) as db:
        db.execute("CREATE TABLE programme (code)")
    db.close()
    client = QdrantClient(":memory:")
    size = models.VectorParams(size=2, distance=models.Distance.COSINE)
    client.create_collection(index.COLLECTION, vectors_config=size)
    points = [models.PointStruct(id=n, vector=[n, 1], payload={"n": n}) for n in (1, 2, 3)]
    client.upsert(index.COLLECTION, points)
    monkeypatch.setattr(index, "qdrant_client", lambda: client)
    return tmp_path


def test_packed_data_can_be_used_after_unpacking(folder):
    bundle = folder / online.BUNDLE
    assert online.pack(bundle) == 3
    online.unpack(bundle, config.DATA)
    online.unpack(bundle, config.DATA)  # again, as after a restart
    assert (config.DATA / "advisor.sqlite").exists()
    copy = QdrantClient(path=str(config.VECTORS))
    [best] = copy.query_points(index.COLLECTION, query=[3.0, 1.0], limit=1).points
    assert best.payload == {"n": 3}
    copy.close()


def test_download_does_not_send_the_token_to_the_storage(tmp_path):
    def github(request):
        if request.url.host == "storage.example":
            assert "authorization" not in request.headers
            return httpx.Response(200, content=b"data")
        assert request.headers["authorization"] == "Bearer secret"
        if request.url.path.endswith("/releases/tags/data"):
            asset = {"name": online.BUNDLE, "url": f"{online.API}/a/b/releases/assets/1"}
            return httpx.Response(200, json={"assets": [asset]})
        return httpx.Response(302, headers={"location": "https://storage.example/file"})

    headers = {"Authorization": "Bearer secret"}
    with httpx.Client(transport=httpx.MockTransport(github), headers=headers) as client:
        online.download(client, "a/b", tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == b"data"


def test_data_is_not_published_to_a_public_repository(monkeypatch):
    result = subprocess.CompletedProcess([], 0, stdout="PUBLIC\n")
    monkeypatch.setattr(online.subprocess, "run", lambda *_, **__: result)
    monkeypatch.setattr(online, "pack", lambda _: pytest.fail("must not get this far"))
    with pytest.raises(RuntimeError, match="not private"):
        online.publish()


def test_nothing_is_downloaded_without_a_token(monkeypatch):
    monkeypatch.setattr(online, "settings", lambda: online.Online(data_token=None))
    monkeypatch.setattr(online, "download", lambda *_: pytest.fail("must not download"))
    online.fetch()


def test_server_reads_vectors_from_files(folder, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(config, "VECTORS", folder / "vectors")
    token = online.Online(data_token=SecretStr("x"))
    monkeypatch.setattr(online, "settings", lambda: token)
    client = index.qdrant_client.__wrapped__()
    assert not client.collection_exists(index.COLLECTION)
    client.close()
    assert (folder / "vectors").exists()


def test_budget_starts_again_on_a_new_day(monkeypatch):
    monkeypatch.setattr(budget, "_spent", 0.0)
    budget.add(0.2)
    budget.add(0.1)
    assert budget.spent() == pytest.approx(0.3)
    monkeypatch.setattr(budget, "_day", date(2020, 1, 1))
    assert budget.spent() == 0
