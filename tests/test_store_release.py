import json
import tempfile
import unittest
from pathlib import Path

from store.build_store_package import load_config, validate_version
from alert_ui import PACKAGE_APP_ID


class StoreReleaseTests(unittest.TestCase):
    def setUp(self):
        self.config_path = Path(__file__).parents[1] / "store" / "store_identity.json"

    def test_partner_center_identity_is_exact_and_qa_markers_absent(self):
        config = load_config(self.config_path)
        self.assertEqual(config["identity_name"], "OkinawaDesktopTools.CPU-GPU")
        self.assertEqual(config["publisher"], "CN=46263F21-A700-41DB-8C9B-114C22FB82FC")
        self.assertEqual(config["store_product_id"], "9P8RHDR256TM")
        self.assertEqual(config["store_version"], "UNKNOWN_HOLD")

    def test_notification_app_id_matches_manifest_identity(self):
        config = load_config(self.config_path)
        self.assertEqual(config["app_id"], PACKAGE_APP_ID)

    def test_store_version_rules(self):
        self.assertEqual(validate_version("1.0.0.0"), "1.0.0.0")
        for value in ("0.1.0.0", "1.0.0.1", "1.2", "UNKNOWN_HOLD"):
            with self.assertRaises(ValueError):
                validate_version(value)

    def test_qa_identity_is_rejected(self):
        data = json.loads(self.config_path.read_text(encoding="utf-8"))
        data["identity_name"] = "QATEST.Forbidden"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "identity.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
