import unittest
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
ANDROID = ROOT / "mobile_android" / "DPN_Aqua_Labs_Mobile"
APP = ANDROID / "app" / "src" / "main"


class AndroidProjectTests(unittest.TestCase):
    def test_gradle_wrapper_is_pinned_and_manifest_matches_sdk(self):
        wrapper = ANDROID / "gradle" / "wrapper" / "gradle-wrapper.properties"
        gradlew = ANDROID / "gradlew.bat"
        self.assertTrue(wrapper.is_file())
        self.assertTrue(gradlew.is_file())
        properties = wrapper.read_text(encoding="utf-8")
        self.assertIn("gradle-9.6.0-bin.zip", properties)

        manifest = ET.parse(APP / "AndroidManifest.xml").getroot()
        application = manifest.find("application")
        if application is None:
            self.fail("Android manifest is missing an application element")
        attrs = application.attrib
        self.assertEqual(attrs.get("{http://schemas.android.com/apk/res/android}allowBackup"), "false")
        self.assertEqual(attrs.get("{http://schemas.android.com/apk/res/android}usesCleartextTraffic"), "false")
        self.assertIn("network_security_config", attrs.get("{http://schemas.android.com/apk/res/android}networkSecurityConfig", ""))

    def test_androidx_and_camera_permissions_are_explicit(self):
        gradle_properties = (ANDROID / "gradle.properties").read_text(encoding="utf-8")
        self.assertIn("android.useAndroidX=true", gradle_properties)

        manifest_text = (APP / "AndroidManifest.xml").read_text(encoding="utf-8")
        for permission in (
            "android.permission.INTERNET",
            "android.permission.ACCESS_NETWORK_STATE",
            "android.permission.CAMERA",
        ):
            self.assertIn(permission, manifest_text)

    def test_webview_mixed_content_is_denied_and_external_code_is_sandboxed(self):
        source = (APP / "java" / "com" / "dpntechnology" / "aqualabsmobile" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn("MIXED_CONTENT_NEVER_ALLOW", source)
        self.assertNotIn("MIXED_CONTENT_ALWAYS_ALLOW", source)
        self.assertIn("setAllowFileAccess(false)", source)
        self.assertIn("setAllowContentAccess(false)", source)


if __name__ == "__main__":
    unittest.main()
