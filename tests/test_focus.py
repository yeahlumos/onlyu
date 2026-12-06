"""Windows window-management regression with a disposable test window."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QWidget
import win32api
import win32con
import win32gui

from focus import BackgroundWeChat


class WindowGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_background_ordinary_strict_and_restore(self):
        widget = QWidget()
        widget.resize(500, 500)
        widget.move(200, 200)
        widget.show()
        self.application.processEvents()
        hwnd = int(widget.winId())
        original = win32gui.GetWindowRect(hwnd)
        original_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        with TemporaryDirectory() as folder, patch("focus.wechat_window", return_value=hwnd):
            controller = BackgroundWeChat(Path(folder) / "state.json")
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
                controller.maintain()
                self.assertFalse(win32gui.IsWindowVisible(hwnd))
                self.assertEqual(win32gui.GetWindowRect(hwnd), original)
                controller.open_wechat()
                self.assertEqual(win32gui.GetWindowRect(hwnd), original)
                self.assertEqual(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE), original_style)
                controller.set_mode("strict")
                controller.maintain()
                self.assertFalse(win32gui.IsWindowVisible(hwnd))
                with self.assertRaises(RuntimeError):
                    controller.open_wechat()
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
                controller.maintain()
                self.assertFalse(win32gui.IsWindowVisible(hwnd))
                self.assertEqual(win32gui.GetWindowRect(hwnd), original)
                controller.set_mode("normal")
                controller.open_wechat()
                self.assertTrue(win32gui.IsWindowVisible(hwnd))
                win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                controller.maintain()
                self.assertTrue(win32gui.IsIconic(hwnd))
                controller.shutdown()
                self.assertTrue(win32gui.IsIconic(hwnd))
            finally:
                controller.shutdown()
                widget.close()


if __name__ == "__main__":
    unittest.main()
