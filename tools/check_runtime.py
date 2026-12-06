"""Regression: python check_runtime.py. No WeChat access, no messages sent."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PyQt6.QtCore import QTimer, QRect, QPoint, QPointF, QEvent, Qt
from PyQt6.QtGui import QMouseEvent, QActionGroup
from PyQt6.QtWidgets import QApplication

import app
from core import Config, Rule, Session, Message


def main():
    original_exec = QApplication.exec
    counter = [0]
    failures = []
    class TestScreen:
        def availableGeometry(self):
            return QRect(6000, 6000, 1200, 900)

    class FakeMonitor:
        backend = "test database"
        def __init__(self):
            self.targets = {"wxid_test": "Verifier"}
            self.errors = []
        def configure(self, rules, reset=False):
            pass
        def sessions(self):
            return [Session("Verifier", "", 0)]
        def status(self):
            return "已读取 1 个通知对象"
        def poll(self, emit):
            counter[0] += 1
            if counter[0] in (3, 4):
                emit(Message("Verifier", "first" if counter[0] == 3 else "second"))

    def controlled_exec(application):
        def check_hidden_panel():
            try:
                panel = next(w for w in QApplication.topLevelWidgets() if w.objectName() == "popover")
                assert not panel.isVisible(), "Startup must be tray-only"
                assert panel.config.mode == "paused", "Each launch must start paused"
                panel.commit(mode="normal")
                panel.present()
                panel.close()
                assert not panel.isVisible()
            except Exception as error:
                failures.append(error)

        def check_alerts():
            try:
                panel = next(w for w in QApplication.topLevelWidgets() if w.objectName() == "popover")
                card = next(w for w in QApplication.topLevelWidgets() if w.objectName() == "card")
                assert not panel.isVisible()
                assert counter[0] >= 7, counter
                assert card.isVisible(), "Alert must persist beyond the old automatic timeout"
                assert card.current.preview == "first"
                assert len(card.pending) == 1 and card.pending[0].preview == "second"
                assert card.geometry().center() == TestScreen().availableGeometry().center()
                card.close()
                assert card.isVisible(), "Window close must not bypass explicit acknowledgement"
                card.confirm.click()
                assert card.current.preview == "second" and card.isVisible()
                card.confirm.click()
                assert not card.isVisible()
                # All modes share one source of truth in panel, tray and file.
                for value in ("strict", "paused", "normal"):
                    panel.mode_select.setCurrentIndex(panel.mode_select.findData(value))
                    assert Config.load(app.ROOT / "config.json").mode == value
                    groups = application.findChildren(QActionGroup)
                    assert len(groups) == 1
                    assert sum(action.isChecked() for action in groups[0].actions()) == 1
                start = panel.pos()
                local = QPointF(8, 8)
                global_start = QPointF(panel.mapToGlobal(QPoint(8, 8)))
                press = QMouseEvent(QEvent.Type.MouseButtonPress, local, global_start,
                                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
                application.sendEvent(panel.surface, press)
                move = QMouseEvent(QEvent.Type.MouseMove, local + QPointF(30, 20), global_start + QPointF(30, 20),
                                   Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
                application.sendEvent(panel.surface, move)
                release = QMouseEvent(QEvent.Type.MouseButtonRelease, local, global_start + QPointF(30, 20),
                                      Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
                application.sendEvent(panel.surface, release)
                assert panel.pos() == start + QPoint(30, 20)
                import json
                health = json.loads((app.ROOT / "runtime-status.json").read_text(encoding="utf-8"))
                assert not health["panel_visible"] and health["successful_scans"] >= 1
                print("PASS: tray background scanning, persistent queued alerts, mutually exclusive modes, config migration, draggable panel, runtime heartbeat", flush=True)
            except Exception as error:
                failures.append(error)
                print("FAIL:", repr(error), flush=True)
            finally:
                for widget in QApplication.topLevelWidgets():
                    if widget.objectName() == "card":
                        widget.shutdown()
                QTimer.singleShot(50, application.quit)

        QTimer.singleShot(350, check_hidden_panel)
        QTimer.singleShot(7000, check_alerts)
        return original_exec()

    with TemporaryDirectory() as folder:
        app.ROOT = Path(folder)
        Config(whitelist=[Rule("Verifier")], poll_seconds=.8).save(app.ROOT / "config.json")
        with patch.object(QApplication, "exec", controlled_exec), \
                patch.object(QApplication, "screenAt", return_value=TestScreen()), \
                patch("db_monitor.DatabaseMonitor", FakeMonitor), \
                patch("focus.BackgroundWeChat.maintain", lambda self: None), \
                patch.object(sys, "argv", ["app.py"]):
            assert app.main() == 0
    assert not failures, failures


if __name__ == "__main__":
    main()
