
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from app.services.persistence import (
    append_audit_event,
    get_persisted_audit_events,
)


def calculate_hash(event_data: dict) -> str:
    """
    Calculate a deterministic SHA-256 hash for an audit event.

    Dictionary keys are sorted and JSON separators are fixed so that
    the same event always produces the same hash.
    """
    canonical_data = json.dumps(
        event_data,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )

    return hashlib.sha256(canonical_data.encode("utf-8")).hexdigest()


def _normalize_event(row: dict) -> dict:
    """
    Normalize a database audit-event row into the format used
    for hash verification and API responses.
    """
    event = dict(row)

    if event.get("event_id") is not None:
        event["event_id"] = str(event["event_id"])

    if event.get("request_id") is not None:
        event["request_id"] = str(event["request_id"])

    timestamp = event.get("timestamp") or event.get("event_timestamp")

    if isinstance(timestamp, datetime):
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        timestamp = timestamp.astimezone(timezone.utc).isoformat()

    event["timestamp"] = timestamp

    # Database-specific fields are not part of the event hash.
    event.pop("event_timestamp", None)
    event.pop("event_sequence", None)

    return event


def _get_all_events() -> list:
    """
    Retrieve persisted events in their database sequence order.
    """
    rows = get_persisted_audit_events()

    return [_normalize_event(row) for row in rows]


def record_audit_event(
    request_id,
    action: str,
    actor: str,
    details: dict | None = None,
):
    """
    Persist a new audit event.

    append_audit_event() is responsible for:
    - Serializing concurrent audit writes.
    - Assigning the previous event hash.
    - Assigning the event timestamp.
    - Calculating the event hash.
    - Inserting the event into the database.

    This prevents separate application processes from building
    competing audit-chain branches.
    """
    event = {
        "event_id": str(uuid4()),
        "request_id": str(request_id),
        "action": action,
        "actor": actor,
        "details": details if details is not None else {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return append_audit_event(event)


def get_audit_events(request_id=None) -> list:
    """
    Return persisted audit events.

    If request_id is provided, return only events associated
    with that request.
    """
    events = _get_all_events()

    if request_id is not None:
        request_id = str(request_id)

        events = [
            event
            for event in events
            if event.get("request_id") == request_id
        ]

    return events


def _verify_events(events: list) -> bool:
    """
    Verify the complete hash chain.

    Every event must:
    1. Reference the previous event's hash.
    2. Have a valid SHA-256 hash of its own contents.
    """
    expected_previous_hash = "GENESIS"

    for event in events:
        stored_hash = event.get("event_hash")
        stored_previous_hash = event.get("previous_hash")

        if not stored_hash or not stored_previous_hash:
            return False

        if stored_previous_hash != expected_previous_hash:
            return False

        event_payload = {
            key: value
            for key, value in event.items()
            if key != "event_hash"
        }

        calculated_hash = calculate_hash(event_payload)

        if calculated_hash != stored_hash:
            return False

        expected_previous_hash = stored_hash

    return True


def verify_audit_chain() -> bool:
    """
    Verify the complete persisted audit chain.

    Returns True only when every event and chain link is valid.
    """
    try:
        events = _get_all_events()
        return _verify_events(events)

    except Exception:
        return False


def test_tampering() -> bool:
    """
    Test whether the audit-chain verifier detects a modified event.

    This operates on a local copy. It does not modify database records.

    Returns:
        True: tampering was detected.
        False: no event was available or tampering was not detected.
    """
    try:
        events = _get_all_events()

        if not events:
            return False

        tampered_events = [dict(event) for event in events]

        original_details = tampered_events[0].get("details")

        if isinstance(original_details, dict):
            tampered_events[0]["details"] = {
                **original_details,
                "_tampering_test": True,
            }
        else:
            tampered_events[0]["details"] = {
                "_tampering_test": True,
                "original_value": original_details,
            }

        return not _verify_events(tampered_events)

    except Exception:
        return False


def anchor_audit_root_to_s3(
    bucket_name: str,
    s3_client=None,
    object_lock_days: int = 365,
    use_object_lock: bool = False,
) -> dict:
    """
    Export the latest SHA-256 audit chain root hash to immutable S3 storage
    (S3 Object Lock in Compliance Mode when enabled).
    """
    import os
    from datetime import timedelta

    events = _get_all_events()
    if not events:
        raise ValueError("No audit events available to anchor")

    if not _verify_events(events):
        raise RuntimeError("Audit chain integrity check failed; refusing to anchor")

    latest = events[-1]
    now = datetime.now(timezone.utc)
    payload = {
        "anchored_at": now.isoformat(),
        "total_events": len(events),
        "latest_event_id": latest.get("event_id"),
        "root_hash": latest.get("event_hash"),
    }
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    key = f"audit-anchors/{now.strftime('%Y-%m-%d')}/{latest.get('event_hash')}.json"

    if s3_client is None:
        import boto3
        s3_client = boto3.client(
            "s3",
            region_name=os.getenv("AWS_REGION", "ap-south-1"),
        )

    put_kwargs = {
        "Bucket": bucket_name,
        "Key": key,
        "Body": body,
        "ContentType": "application/json",
    }
    if use_object_lock:
        put_kwargs["ObjectLockMode"] = "COMPLIANCE"
        put_kwargs["ObjectLockRetainUntilDate"] = now + timedelta(days=object_lock_days)

    s3_client.put_object(**put_kwargs)
    return {**payload, "bucket": bucket_name, "key": key, "object_lock": use_object_lock}
