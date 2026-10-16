"""Unit tests for Hardware Gauntlet privacy, data retention, and compliance."""

import os
import unittest
from hwscan.core.privacy import get_privacy_statement, purge_local_data
from hwscan.core.update_channel import get_secure_app_data_dir


class TestPrivacy(unittest.TestCase):
    def test_privacy_statement(self):
        stmt = get_privacy_statement()
        self.assertIn("Privacy Guarantee", stmt)
        self.assertIn("GDPR", stmt)
        self.assertIn("100% Local Execution", stmt)
        self.assertIn("PII Anonymization", stmt)

    def test_purge_local_data(self):
        # Create a dummy scratch file in local appdata to test purge
        appdata = get_secure_app_data_dir()
        os.makedirs(appdata, exist_ok=True)
        dummy_file = os.path.join(appdata, "test_purge_dummy.tmp")
        with open(dummy_file, "w") as f:
            f.write("temporary data")

        self.assertTrue(os.path.exists(dummy_file))

        res = purge_local_data()
        self.assertTrue(res["success"])
        self.assertFalse(os.path.exists(dummy_file))


if __name__ == "__main__":
    unittest.main()
