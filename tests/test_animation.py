"""Check animation visibility/lifecycle and acknowledgement hit area."""
import unittest

from PyQt6.QtCore import QEventLoop, QTimer, Qt
from PyQt6.QtWidgets import QApplication

from core import Config, Message
from ui import FloatingToast


class CatAnimationTests(unittest.TestCase):
    def test_visible_animation_and_confirm(self):
        application = QApplication.instance() or QApplication([])
        card = FloatingToast(lambda: Config())
        try:
            self.assertTrue(card.cat.sheet.isNull())
            card.present(Message("动画检查", "消息内容"))
            card.move(-5000, -5000)
            loop = QEventLoop()
            QTimer.singleShot(120, loop.quit)
            loop.exec()
            self.assertTrue(card.cat.available)
            self.assertTrue(card.cat.timer.isActive())
            self.assertGreater(card.cat.frame, 0)
            self.assertTrue(card.cat.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
            self.assertLess(card.cat.geometry().bottom(), card.confirm.y())
            self.assertEqual(card.timestamp.text(), card.current.time)
            self.assertEqual(card.title.toolTip(), "")
            card.confirm.click()
            self.assertFalse(card.cat.timer.isActive())
            self.assertTrue(card.cat.sheet.isNull())
            card.present(Message("第二条", "重新加载动画"))
            self.assertFalse(card.cat.sheet.isNull())
            self.assertTrue(card.cat.timer.isActive())
        finally:
            card.shutdown()
            card.deleteLater()
            application.processEvents()


if __name__ == "__main__":
    unittest.main()
