
import hashlib
import json
import os
import threading
import uuid

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Audit log storage
AUDIT_FILE = Path(__file__).parent / "audit.jsonl"

# Initial hash for the first event
GENESIS_HASH = "0" * 64

# Protects writes from concurrent threads in this process
_WRITE_LOCK = threading.Lock()


class AuditLogger:
    """
    Append-only, hash-chained audit logger.

    Each event contains the hash of the previous event.
    Any modification to an event breaks the hash chain.
    """

    def __init__(self, file_path: Path = AUDIT_FILE):
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _canonical_json(data: dict[str, Any]) -> bytes:
        """Convert an event into deterministic JSON bytes."""
        return json.dumps(
            data,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    @classmethod
    def _calculate_hash(cls, event: dict[str, Any]) -> str:
        """Calculate SHA-256 hash of an event."""
        event_bytes = cls._canonical_json(event)
        return hashlib.sha256(event_bytes).hexdigest()

    def _read_events(self) -> list[dict[str, Any]]:
        """Read all stored audit events."""
        if not self.file_path.exists():
            return []

        events = []

        with self.file_path.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    raise ValueError(
                        f"Empty audit log entry at line {line_number}"
                    )

                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid JSON at line {line_number}"
                    ) from exc

                if not isinstance(event, dict):
                    raise ValueError(
                        f"Invalid event structure at line {line_number}"
                    )

                events.append(event)

        return events

    def verify(self) -> dict[str, Any]:
        """
        Verify the integrity of the complete audit chain.

        Returns the verification result and the number of valid events.
        """
        try:
            events = self._read_events()
        except (OSError, ValueError) as exc:
            return {
                "valid": False,
                "events_checked": 0,
                "error": str(exc),
            }

        previous_hash = GENESIS_HASH

        for index, event in enumerate(events):
            stored_hash = event.get("event_hash")
            stored_previous_hash = event.get("previous_hash")

            if stored_previous_hash != previous_hash:
                return {
                    "valid": False,
                    "events_checked": index,
                    "tampered_at": index + 1,
                    "error": "Previous hash mismatch",
                }

            event_data = {
                key: value
                for key, value in event.items()
                if key != "event_hash"
            }

            calculated_hash = self._calculate_hash(event_data)

            if stored_hash != calculated_hash:
                return {
                    "valid": False,
                    "events_checked": index,
                    "tampered_at": index + 1,
                    "error": "Event hash mismatch",
                }

            previous_hash = stored_hash

        return {
            "valid": True,
            "events_checked": len(events),
            "last_hash": previous_hash,
            "error": None,
        }

    def log_event(
        self,
        actor: str,
        action: str,
        resource_type: str,
        resource_id: str,
        outcome: str,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Create and append a new audit event.

        Do not put raw PII, passwords, access tokens, or secrets
        in audit event details.
        """

        required_fields = {
            "actor": actor,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
        }

        for field, value in required_fields.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")

        if details is not None and not isinstance(details, dict):
            raise ValueError("details must be a dictionary")

        with _WRITE_LOCK:
            integrity = self.verify()

            if not integrity["valid"]:
                raise RuntimeError(
                    "Audit log integrity check failed. "
                    "Refusing to append a new event."
                )

            previous_hash = integrity["last_hash"]

            event_data = {
                "event_id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor": actor,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "outcome": outcome,
                "details": details or {},
                "previous_hash": previous_hash,
            }

            event_hash = self._calculate_hash(event_data)

            complete_event = {
                **event_data,
                "event_hash": event_hash,
            }

            serialized_event = (
                json.dumps(
                    complete_event,
                    sort_keys=True,
                    ensure_ascii=False,
                ) + "\n"
            ).encode("utf-8")

            # O_APPEND ensures writes are directed to the end of the file.
            file_descriptor = os.open(
                self.file_path,
                os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                0o600,
            )

            try:
                with os.fdopen(file_descriptor, "ab") as file:
                    file.write(serialized_event)
                    file.flush()
                    os.fsync(file.fileno())
            except Exception:
                raise

            return complete_event
