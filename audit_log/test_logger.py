
import json
import tempfile
import unittest

from pathlib import Path

from logger import AuditLogger


class TestAuditLogger(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.log_file = Path(self.temp_dir.name) / "audit.jsonl"
        self.logger = AuditLogger(self.log_file)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_event_is_logged(self):
        event = self.logger.log_event(
            actor="admin",
            action="DSR_REQUEST_CREATED",
            resource_type="DSR_REQUEST",
            resource_id="DSR-001",
            outcome="SUCCESS",
        )

        self.assertIn("event_hash", event)
        self.assertTrue(self.log_file.exists())

    def test_hash_chain_is_valid(self):
        self.logger.log_event(
            actor="admin",
            action="REQUEST_CREATED",
            resource_type="DSR_REQUEST",
            resource_id="DSR-001",
            outcome="SUCCESS",
        )

        self.logger.log_event(
            actor="reviewer",
            action="REQUEST_APPROVED",
            resource_type="DSR_REQUEST",
            resource_id="DSR-001",
            outcome="SUCCESS",
        )

        result = self.logger.verify()

        self.assertTrue(result["valid"])
        self.assertEqual(result["events_checked"], 2)

    def test_tampering_is_detected(self):
        self.logger.log_event(
            actor="admin",
            action="REQUEST_CREATED",
            resource_type="DSR_REQUEST",
            resource_id="DSR-001",
            outcome="SUCCESS",
        )

        event = json.loads(self.log_file.read_text(encoding="utf-8"))
        event["action"] = "REQUEST_DELETED"

        self.log_file.write_text(
            json.dumps(event) + "\n",
            encoding="utf-8",
        )

        result = self.logger.verify()

        self.assertFalse(result["valid"])
        self.assertEqual(result["tampered_at"], 1)


if __name__ == "__main__":
    unittest.main()
