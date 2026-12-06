"""Exercise startup registration in a disposable key, not Windows' Run key."""
import sys
import unittest
from unittest.mock import patch
import uuid
import winreg

import startup


class StartupTests(unittest.TestCase):
    def test_registration_toggle_and_quoted_executable(self):
        key_path = rf"Software\OnlyU-Tests-{uuid.uuid4().hex}"
        executable = r"E:\A folder\OnlyU.exe"
        try:
            with patch.object(startup, "RUN_KEY", key_path), \
                    patch.object(sys, "frozen", True, create=True), \
                    patch.object(sys, "executable", executable):
                self.assertEqual(startup.startup_command(), f'"{executable}"')
                self.assertFalse(startup.is_enabled())
                startup.set_enabled(True)
                self.assertTrue(startup.is_enabled())
                startup.set_enabled(False)
                self.assertFalse(startup.is_enabled())
                startup.set_enabled(False)  # Repeated disable is safe.
        finally:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)


if __name__ == "__main__":
    unittest.main()
