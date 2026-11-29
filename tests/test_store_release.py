import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from store.build_store_package import load_config, validate_version
from alert_ui import (PACKAGE_APP_ID, _run_powershell_hidden,
                      open_notification_settings, show_windows_toast)


class StoreReleaseTests(unittest.TestCase):
    def setUp(self):
        self.config_path = Path(__file__).parents[1] / "store" / "store_identity.json"

    def test_partner_center_identity_is_exact_and_qa_markers_absent(self):
        config = load_config(self.config_path)
        self.assertEqual(config["identity_name"], "OkinawaDesktopTools.CPU-GPU")
        self.assertEqual(config["publisher"], "CN=46263F21-A700-41DB-8C9B-114C22FB82FC")
        self.assertEqual(config["store_product_id"], "9P8RHDR256TM")
        self.assertEqual(config["store_version"], "1.0.0.0")

    def test_notification_app_id_matches_manifest_identity(self):
        config = load_config(self.config_path)
        self.assertEqual(config["app_id"], PACKAGE_APP_ID)

    @patch("alert_ui.os.startfile")
    def test_notification_settings_opens_windows_page(self, startfile):
        with patch("alert_ui.sys.platform", "win32"):
            self.assertTrue(open_notification_settings())
        startfile.assert_called_once_with("ms-settings:notifications")

    def test_notification_settings_is_windows_only(self):
        with patch("alert_ui.sys.platform", "linux"):
            self.assertFalse(open_notification_settings())

    def test_toast_uses_hidden_power_shell_launcher(self):
        with patch("alert_ui.sys.platform", "win32"), \
             patch("alert_ui._run_powershell_hidden") as hidden_launcher:
            show_windows_toast("Alert", "Test")
        hidden_launcher.assert_called_once()

    def test_hidden_power_shell_does_not_create_console(self):
        startupinfo = type("StartupInfo", (), {"dwFlags": 0, "wShowWindow": 1})()
        with patch("alert_ui.sys.platform", "win32"), \
             patch("alert_ui.subprocess.STARTUPINFO", return_value=startupinfo, create=True), \
             patch("alert_ui.subprocess.STARTF_USESHOWWINDOW", 1, create=True), \
             patch("alert_ui.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True), \
             patch("alert_ui.subprocess.Popen") as popen:
            _run_powershell_hidden(command="Write-Output test")
        self.assertEqual(startupinfo.dwFlags, 1)
        self.assertEqual(startupinfo.wShowWindow, 0)
        self.assertEqual(popen.call_args.kwargs["creationflags"], 0x08000000)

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
