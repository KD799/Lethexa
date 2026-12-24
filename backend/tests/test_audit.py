from app.services.audit_logger import calculate_hash, _verify_events


def _build_chain(count=3):
    events = []
    prev_hash = "GENESIS"
    for i in range(count):
        payload = {
            "event_id": f"evt-{i}",
            "request_id": "req-123",
            "action": f"ACTION_{i}",
            "actor": "reviewer@lethexa.local",
            "details": {"step": i},
            "timestamp": f"2026-12-18T10:00:0{i}+00:00",
            "previous_hash": prev_hash,
        }
        entry_hash = calculate_hash(payload)
        payload["event_hash"] = entry_hash
        events.append(payload)
        prev_hash = entry_hash
    return events


def test_audit_hash_chain_valid():
    events = _build_chain(3)
    assert _verify_events(events) is True


def test_audit_hash_chain_detects_single_char_tamper():
    """QA-08: 1-character mutation in historical payload breaks verification."""
    events = _build_chain(3)
    events[1]["action"] = "ACTION_X"
    assert _verify_events(events) is False


def test_audit_hash_chain_detects_broken_link():
    events = _build_chain(3)
    events[2]["previous_hash"] = "0" * 64
    assert _verify_events(events) is False


def test_anchor_audit_root_to_s3_with_moto(monkeypatch):
    """S2.6: Root hash exports cleanly to S3 anchor storage."""
    import boto3
    from moto import mock_aws
    from app.services import audit_logger

    events = _build_chain(2)
    monkeypatch.setattr(audit_logger, "_get_all_events", lambda: events)

    with mock_aws():
        s3 = boto3.client("s3", region_name="ap-south-1")
        s3.create_bucket(
            Bucket="lethexa-audit-anchors",
            CreateBucketConfiguration={"LocationConstraint": "ap-south-1"},
        )
        res = audit_logger.anchor_audit_root_to_s3(
            bucket_name="lethexa-audit-anchors",
            s3_client=s3,
            use_object_lock=False,
        )
        assert res["root_hash"] == events[-1]["event_hash"]
        assert res["total_events"] == 2
        obj = s3.get_object(Bucket="lethexa-audit-anchors", Key=res["key"])
        assert events[-1]["event_hash"].encode("utf-8") in obj["Body"].read()
