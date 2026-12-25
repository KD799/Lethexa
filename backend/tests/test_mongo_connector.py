from pymongo.errors import OperationFailure

from app.connectors import mongo_connector as mc


def test_flatten_doc_skips_id_and_flattens_nested():
    doc = {
        "_id": "abc123",
        "email": "arjun.rao1@example.net",
        "profile": {"phone": "+919876543210", "city": "Bengaluru"},
    }
    flat = mc._flatten_doc(doc)
    assert "_id" not in flat
    assert flat["email"] == "arjun.rao1@example.net"
    assert flat["profile.phone"] == "+919876543210"
    assert flat["profile.city"] == "Bengaluru"


def test_probe_mongo_read_only_verifies_write_block(monkeypatch):
    class _ROCollection:
        def insert_one(self, doc):
            raise OperationFailure("not authorized on lethexa_mongo_source to execute command")

        def drop(self):
            pass

    class _RODb:
        def command(self, cmd):
            return {"ok": 1}

        def __getitem__(self, name):
            return _ROCollection()

    class _ROClient:
        def __getitem__(self, name):
            return _RODb()

        def close(self):
            pass

    monkeypatch.setattr(mc, "_connect_mongo", lambda *args: _ROClient())
    res = mc.probe_mongo_read_only("127.0.0.1", 27017, "lethexa_mongo_source", "lethexa_reader", "secret")
    assert res["connected"] is True
    assert res["write_probe_blocked"] is True
    assert res["read_only_verified"] is True
    assert res["pgvector_available"] is False


def test_scan_mongo_database_returns_metadata_only(monkeypatch):
    sample_docs = [
        {"_id": 1, "email": "arjun.rao1@example.net", "pan": "CDJPR1707V"},
        {"_id": 2, "email": "sneha.kumar2@example.net", "pan": "ABCDE1234F"},
        {"_id": 3, "email": "sanjay.pillai3@example.net", "pan": "PQRSX5678K"},
    ]

    class _FakeCol:
        def find(self):
            class _Cursor:
                def limit(self, n):
                    return sample_docs[:n]
            return _Cursor()

    class _FakeDb:
        def list_collection_names(self):
            return ["customers", "system.views", "__lethexa_ro_probe"]

        def __getitem__(self, name):
            return _FakeCol()

    class _FakeClient:
        def __getitem__(self, name):
            return _FakeDb()

        def close(self):
            pass

    monkeypatch.setattr(mc, "_connect_mongo", lambda *args: _FakeClient())
    cols, fields, findings = mc.scan_mongo_database(
        "127.0.0.1", 27017, "lethexa_mongo_source", "lethexa_reader", "secret"
    )
    assert cols == 1
    assert fields == 2
    cats = {f["category"] for f in findings}
    assert "EMAIL" in cats
    assert "PAN" in cats
    # Zero raw PII values in findings payload
    serialized = str(findings)
    assert "arjun.rao1@example.net" not in serialized
    assert "CDJPR1707V" not in serialized
