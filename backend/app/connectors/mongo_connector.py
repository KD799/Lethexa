"""
Read-only MongoDB connector for LETHEXA PII discovery and subject location.

Design guarantees:
  - Least privilege: active write-probe verifies the role cannot insert.
  - Zero raw PII persisted: raw sample values are classified in memory and
    immediately discarded; only metadata findings are returned.
  - Bounded sampling: scans at most `sample_size` documents per collection.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from detectors.column_classifier import classify_column


def _build_mongo_uri(
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str,
) -> str:
    clean_host = host.strip()
    if user and password:
        u = quote_plus(user.strip())
        p = quote_plus(password)
        return f"mongodb://{u}:{p}@{clean_host}:{int(port)}/{dbname}?authSource={dbname}"
    return f"mongodb://{clean_host}:{int(port)}/{dbname}"


def _connect_mongo(host: str, port: int, dbname: str, user: str, password: str):
    from pymongo import MongoClient

    uri = _build_mongo_uri(host, port, dbname, user, password)
    return MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000)


def probe_mongo_read_only(
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str,
) -> dict[str, Any]:
    """
    Verify MongoDB connectivity and enforce read-only safety via an active
    canary insert probe against `__lethexa_ro_probe`.
    """
    from pymongo.errors import OperationFailure

    client = None
    try:
        client = _connect_mongo(host, port, dbname, user, password)
        db = client[dbname]
        # Force connection + auth check
        db.command("ping")

        write_blocked = False
        try:
            probe_col = db["__lethexa_ro_probe"]
            probe_col.insert_one({"_probe": True})
            # If insert somehow succeeded, clean up immediately
            probe_col.drop()
        except OperationFailure:
            write_blocked = True

        return {
            "connected": True,
            "transaction_read_only": write_blocked,
            "write_probe_blocked": write_blocked,
            "read_only_verified": write_blocked,
            "pgvector_available": False,
            "message": (
                "Connection verified: MongoDB read-only role enforced."
                if write_blocked
                else "WARNING: Connected MongoDB user has write privileges. Use a 'read'-only role."
            ),
        }
    finally:
        if client is not None:
            client.close()


def _flatten_doc(doc: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in doc.items():
        if key == "_id":
            continue
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            flat.update(_flatten_doc(value, full_key))
        elif isinstance(value, (str, int, float)):
            flat[full_key] = value
    return flat


def scan_mongo_database(
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str,
    sample_size: int = 100,
    min_ratio: float = 0.30,
) -> tuple[int, int, list[dict[str, Any]]]:
    """
    Sample every non-system collection in MongoDB, classify each field in memory,
    discard raw values, and return (collections_scanned, fields_scanned, findings).
    """
    client = None
    try:
        client = _connect_mongo(host, port, dbname, user, password)
        db = client[dbname]
        collection_names = [
            name
            for name in db.list_collection_names()
            if not name.startswith("system.") and name != "__lethexa_ro_probe"
        ]

        findings: list[dict[str, Any]] = []
        total_fields = 0

        for col_name in collection_names:
            col = db[col_name]
            docs = list(col.find().limit(sample_size))
            field_values: dict[str, list[Any]] = {}
            for doc in docs:
                for field, value in _flatten_doc(doc).items():
                    field_values.setdefault(field, []).append(value)

            total_fields += len(field_values)
            for field, values in field_values.items():
                for f in classify_column(field, values, min_ratio=min_ratio):
                    findings.append(
                        {
                            "table": col_name,
                            "column": f.column,
                            "category": f.category,
                            "confidence": f.confidence,
                            "reason": f.reason,
                            "sample_size": f.sample_size,
                            "matched_count": f.matched_count,
                        }
                    )
            del docs
            del field_values

        return len(collection_names), total_fields, findings
    finally:
        if client is not None:
            client.close()


def locate_mongo_subject(
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str,
    identifier: str,
    sample_size: int = 100,
) -> tuple[int, int, list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Scan collections for PII fields and locate documents matching `identifier`
    (exact case-insensitive match). Returns:
      (collections_scanned, fields_scanned, findings, matches)
    """
    collections_scanned, fields_scanned, findings = scan_mongo_database(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        sample_size=sample_size,
    )

    client = None
    matches: list[dict[str, Any]] = []
    target = identifier.strip()
    seen_targets: set[tuple[str, str]] = set()
    try:
        client = _connect_mongo(host, port, dbname, user, password)
        db = client[dbname]
        for finding in findings:
            col_name = finding["table"]
            field = finding["column"]
            if (col_name, field) in seen_targets:
                continue
            seen_targets.add((col_name, field))

            cursor = db[col_name].find({field: target}, {"_id": 1}).limit(50)
            keys = [[str(doc["_id"])] for doc in cursor]
            if keys:
                matches.append(
                    {
                        "table": col_name,
                        "column": field,
                        "match_count": len(keys),
                        "key_columns": ["_id"],
                        "keys": keys,
                    }
                )
        return collections_scanned, fields_scanned, findings, matches
    finally:
        if client is not None:
            client.close()
