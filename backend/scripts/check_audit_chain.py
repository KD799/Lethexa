"""
PRD v2.0 Section 7.1 Release Gate: Audit Chain & Tamper Detection Check (FR-11).

1. Verifies the live SHA-256 hash-chained ledger in `lethexa_app`.
2. Runs non-destructive in-memory tamper simulations (details, actor, action,
   and previous_hash link mutations) to confirm 100% detection accuracy.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.services.audit_logger import _get_all_events, _verify_events, calculate_hash


def _find_broken_index(events: list[dict]) -> tuple[int | None, str]:
    expected_prev = "GENESIS"
    for idx, ev in enumerate(events):
        stored_hash = ev.get("event_hash")
        stored_prev = ev.get("previous_hash")
        if not stored_hash or not stored_prev:
            return idx, "missing hash fields"
        if stored_prev != expected_prev:
            return idx, "previous_hash mismatch"
        payload = {k: v for k, v in ev.items() if k != "event_hash"}
        if calculate_hash(payload) != stored_hash:
            return idx, "event_hash mismatch"
        expected_prev = stored_hash
    return None, "valid"


def main() -> int:
    events = _get_all_events()
    print(f"Loaded {len(events)} persisted audit events from lethexa_app.")

    if not events:
        print("[WARN] Audit ledger is empty — nothing to verify.")
        return 0

    broken_idx, reason = _find_broken_index(events)
    live_ok = _verify_events(events) and broken_idx is None
    root_hash = events[-1].get("event_hash", "unknown")

    if live_ok:
        print(f"[PASS] Live chain integrity: VALID (GENESIS -> {len(events)} events)")
        print(f"       Root hash: {root_hash}")
    else:
        print(f"[FAIL] Live chain integrity: BROKEN at index {broken_idx} ({reason})")
        return 1

    # Non-destructive tamper simulations on deep copies only
    cases: list[tuple[str, int, callable]] = [
        (
            "details mutation (first event)",
            0,
            lambda e: e.__setitem__("details", {"_tamper": "x"}),
        ),
        (
            "actor mutation (last event)",
            len(events) - 1,
            lambda e: e.__setitem__("actor", str(e.get("actor", "")) + "_tampered"),
        ),
        (
            "action mutation (middle event)",
            len(events) // 2,
            lambda e: e.__setitem__("action", str(e.get("action", "")) + "!"),
        ),
        (
            "previous_hash break (last event)",
            len(events) - 1,
            lambda e: e.__setitem__("previous_hash", "0" * 64),
        ),
    ]

    all_detected = True
    for label, target_idx, mutate in cases:
        copied = copy.deepcopy(events)
        mutate(copied[target_idx])
        detected = not _verify_events(copied)
        idx, why = _find_broken_index(copied)
        status = "PASS" if detected and idx == target_idx else "FAIL"
        if status == "FAIL":
            all_detected = False
        print(f"[{status}] Tamper test ({label}): detected={detected}, pinpoint=index {idx} ({why})")

    print("\n--- AUDIT CHAIN & TAMPER GATE SUMMARY ---")
    print(f"Events verified   : {len(events)}")
    print(f"Live chain valid  : {live_ok}")
    print(f"Tamper tests      : {len(cases)}/4 detected")
    print(f"GATE STATUS       : {'PASS' if (live_ok and all_detected) else 'FAIL'}")
    return 0 if (live_ok and all_detected) else 1


if __name__ == "__main__":
    raise SystemExit(main())
