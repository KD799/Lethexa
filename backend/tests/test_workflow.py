import pytest
from unittest.mock import MagicMock

from app.connectors.dependency import expand_deletion_records
from app.services import deletion_execution


class _FakeCursor:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return self._rows


class _FakeExpandConn:
    """In-memory mock connection simulating FK child lookups."""

    def __init__(self, table_rows):
        self.table_rows = table_rows

    def execute(self, query, params):
        sql_text = repr(query)
        parent_val = params[0]
        for table, rows in self.table_rows.items():
            if f"Identifier({table!r})" in sql_text:
                return _FakeCursor([(r,) for r in rows.get(parent_val, [])])
        return _FakeCursor([])


def test_expand_deletion_records_child_first_order():
    conn = _FakeExpandConn(
        {
            "addresses": {101: [11]},
            "app_logs": {101: []},
            "orders": {101: [501]},
            "support_tickets": {101: [701]},
            "delivery_logs": {501: [901]},
            "order_items": {501: [801, 802]},
            "payments": {501: [601]},
        }
    )

    direct = [{"table": "customers", "record_reference": {"customer_id": 101}}]
    expanded = expand_deletion_records(conn, direct)

    tables = [r["table"] for r in expanded]
    # Children of orders (depth 2) must appear before orders (depth 1),
    # and orders/addresses/support_tickets must appear before customers (depth 0).
    assert "customers" in tables
    assert "orders" in tables
    assert "order_items" in tables
    assert "payments" in tables
    assert "delivery_logs" in tables
    assert tables.index("order_items") < tables.index("orders")
    assert tables.index("payments") < tables.index("orders")
    assert tables.index("delivery_logs") < tables.index("orders")
    assert tables.index("orders") < tables.index("customers")
    assert tables.index("addresses") < tables.index("customers")
    assert tables.index("support_tickets") < tables.index("customers")


def _sample_plan():
    return {
        "dry_run": True,
        "records": [
            {
                "table": "order_items",
                "record_reference": {"item_id": 801},
                "deletion_order": 0,
                "proposed_action": "DELETE",
            },
            {
                "table": "payments",
                "record_reference": {"payment_id": 601},
                "deletion_order": 1,
                "proposed_action": "DELETE",
            },
            {
                "table": "orders",
                "record_reference": {"order_id": 501},
                "deletion_order": 2,
                "proposed_action": "DELETE",
            },
            {
                "table": "customers",
                "record_reference": {"customer_id": 101},
                "deletion_order": 3,
                "proposed_action": "DELETE",
            },
        ],
    }


def _patch_persistence(monkeypatch, existing_execution=None, reviewer_id="admin@lethexa.local"):
    monkeypatch.setattr(
        deletion_execution,
        "get_persisted_request",
        lambda rid: {
            "request_id": rid,
            "request_type": "deletion",
            "status": "approved",
            "email": "subject@example.com",
        },
    )
    monkeypatch.setattr(
        deletion_execution,
        "get_persisted_verification",
        lambda rid: {"status": "verified"},
    )
    monkeypatch.setattr(
        deletion_execution,
        "get_persisted_approval",
        lambda rid: {
            "decision": "approved",
            "reviewer_role": "admin",
            "reviewer_id": reviewer_id,
        },
    )
    monkeypatch.setattr(
        deletion_execution,
        "get_persisted_plan",
        lambda rid: {"status": "preview", "plan_data": _sample_plan()},
    )
    monkeypatch.setattr(
        deletion_execution,
        "get_persisted_execution",
        lambda rid: existing_execution,
    )


def test_forced_failure_triggers_full_rollback(monkeypatch):
    """QA-06 / S1.3: Simulated SQL fault at step 3 rolls back entire transaction."""
    _patch_persistence(
        monkeypatch,
        existing_execution={"status": "dry_run_rolled_back", "execution_data": {}},
    )

    saved_calls = []
    monkeypatch.setattr(
        deletion_execution,
        "save_execution_once",
        lambda rid, rec: saved_calls.append(rec) or True,
    )
    monkeypatch.setattr(
        deletion_execution,
        "record_audit_event",
        lambda **kwargs: None,
    )

    cursor = MagicMock()
    cursor.rowcount = 1
    call_count = {"n": 0}

    def execute_side_effect(query, params):
        call_count["n"] += 1
        if call_count["n"] == 3:
            raise RuntimeError("Simulated FK constraint failure at step 3")

    cursor.execute.side_effect = execute_side_effect

    conn = MagicMock()
    conn.cursor.return_value = cursor
    monkeypatch.setattr(deletion_execution, "connect_executor", lambda: conn)

    result, err = deletion_execution.execute_deletion("req-rollback-1", dry_run=False)

    assert result is None
    assert "Simulated FK constraint failure" in err
    assert conn.rollback.called
    conn.commit.assert_not_called()
    assert saved_calls == []


def test_dry_run_executes_and_rolls_back(monkeypatch):
    """Dry-run executes all statements in transaction and rolls back with 0 deleted."""
    _patch_persistence(monkeypatch, existing_execution=None)

    saved_calls = []
    monkeypatch.setattr(
        deletion_execution,
        "save_execution_once",
        lambda rid, rec: saved_calls.append(rec) or True,
    )
    monkeypatch.setattr(
        deletion_execution,
        "record_audit_event",
        lambda **kwargs: None,
    )

    cursor = MagicMock()
    cursor.rowcount = 1
    conn = MagicMock()
    conn.cursor.return_value = cursor
    monkeypatch.setattr(deletion_execution, "connect_executor", lambda: conn)

    result, err = deletion_execution.execute_deletion("req-dryrun-1", dry_run=True)

    assert err is None
    assert result["status"] == "dry_run_rolled_back"
    assert result["dry_run"] is True
    assert result["records_validated"] == 4
    assert result["records_deleted"] == 0
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()
    assert len(saved_calls) == 1


def test_self_approval_blocked_in_execution(monkeypatch):
    """Requester cannot approve their own deletion request."""
    _patch_persistence(monkeypatch, reviewer_id="subject@example.com")

    result, err = deletion_execution.execute_deletion("req-self-1", dry_run=True)

    assert result is None
    assert "cannot approve their own deletion" in err


def test_hybrid_hard_delete_and_mask_mode(monkeypatch):
    """QA-07 / S2.3: Customers/orders hard-deleted while payments row is masked."""
    _patch_persistence(
        monkeypatch,
        existing_execution={"status": "dry_run_rolled_back", "execution_data": {}},
    )
    hybrid_plan = {
        "dry_run": True,
        "records": [
            {
                "table": "order_items",
                "record_reference": {"item_id": 801},
                "deletion_order": 0,
                "proposed_action": "DELETE",
            },
            {
                "table": "payments",
                "record_reference": {"payment_id": 601},
                "deletion_order": 1,
                "proposed_action": "MASK_ANONYMIZE",
            },
            {
                "table": "orders",
                "record_reference": {"order_id": 501},
                "deletion_order": 2,
                "proposed_action": "DELETE",
            },
            {
                "table": "customers",
                "record_reference": {"customer_id": 101},
                "deletion_order": 3,
                "proposed_action": "DELETE",
            },
        ],
    }
    monkeypatch.setattr(
        deletion_execution,
        "get_persisted_plan",
        lambda rid: {"status": "preview", "plan_data": hybrid_plan},
    )
    monkeypatch.setattr(
        deletion_execution,
        "save_execution_once",
        lambda rid, rec: True,
    )
    monkeypatch.setattr(
        deletion_execution,
        "record_audit_event",
        lambda **kwargs: None,
    )

    executed_queries = []
    cursor = MagicMock()
    cursor.rowcount = 1
    cursor.fetchone.return_value = (None,)
    cursor.execute.side_effect = lambda q, p=None: executed_queries.append((repr(q), p))

    conn = MagicMock()
    conn.cursor.return_value = cursor
    monkeypatch.setattr(deletion_execution, "connect_executor", lambda: conn)

    result, err = deletion_execution.execute_deletion("req-hybrid-1", dry_run=False)

    assert err is None
    assert result["status"] == "permanently_deleted"
    assert result["records_deleted"] == 3
    assert result["records_masked"] == 1
    conn.commit.assert_called_once()
    # Verify payments used UPDATE with redacted token and NULL order_id
    payment_q, payment_p = executed_queries[1]
    assert "UPDATE public." in payment_q
    assert "Identifier('payments')" in payment_q
    assert payment_p[0].startswith("erased_") and payment_p[0].endswith("@redacted.local")
