"""Run: python -m unittest -v"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core import Config, Detector, Rule, Session, parse_session


class CoreTests(unittest.TestCase):
    def test_baseline_filter_repeat_and_resume(self):
        rules = [Rule("老师"), Rule("项目", "contains")]
        detector = Detector()
        self.assertEqual(detector.update([Session("老师", "旧消息", 2)], rules), [])
        incoming = [Session("老师", "新消息", 3), Session("广告", "打扰", 1),
                    Session("项目讨论群", "开会", 1)]
        self.assertEqual([m.sender for m in detector.update(incoming, rules)], ["老师", "项目讨论群"])
        self.assertEqual(detector.update(incoming, rules), [])
        self.assertEqual(detector.update([Session("老师", "已读", 0)], rules), [])
        self.assertEqual(len(detector.update([Session("老师", "下一条", 1)], rules)), 1)
        self.assertEqual(Detector().update(incoming, rules), [])

    def test_capped_count_and_temporarily_missing_row(self):
        detector = Detector()
        rules = [Rule("老师")]
        detector.update([Session("老师", "第一条", 99)], rules)
        self.assertEqual(len(detector.update([Session("老师", "第二条", 99)], rules)), 1)
        detector.update([], rules)
        self.assertEqual(detector.update([Session("老师", "第二条", 99)], rules), [])

    def test_parse_and_config_roundtrip(self):
        config = Config()
        self.assertEqual(parse_session("老师\n3条新消息\n明天交作业\n12:34", config.unread_regex),
                         Session("老师", "明天交作业", 3))
        self.assertEqual(parse_session("老师\n普通摘要", config.unread_regex).unread, 0)
        self.assertEqual(parse_session("老师\n我发了3条消息给你", config.unread_regex).unread, 0)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config.whitelist = [Rule("老师")]
            config.save(path)
            self.assertEqual(Config.load(path), config)
        for config in (Config(whitelist=[Rule("")]), Config(poll_seconds=0),
                       Config(unread_regex="\\d+"), Config(whitelist=[Rule("a")] * 6),
                       Config(mode="both")):
            with self.assertRaises(ValueError):
                config.validate()

    def test_disabled_contacts_are_retained_but_never_alert(self):
        rules = [Rule("老师", enabled=False), Rule("项目", "contains", enabled=False)]
        detector = Detector()
        detector.update([], rules)
        self.assertEqual(detector.update([Session("老师", "新消息", 1),
                                          Session("项目群", "开会", 2)], rules), [])
        config = Config(whitelist=[Rule(str(i), enabled=False) for i in range(12)])
        config.validate()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            config.save(path)
            self.assertEqual(Config.load(path), config)
        self.assertTrue(Rule("老师").enabled)

    def test_selected_chat_and_same_text_unread_counts(self):
        detector = Detector()
        rules = [Rule("老师")]
        detector.update([Session("老师", "111", 0, "old", True)], rules)
        self.assertEqual(len(detector.update([Session("老师", "111", 0, "new", True)], rules)), 1)
        self.assertEqual(detector.update([Session("老师", "111", 0, "new", True)], rules), [])
        self.assertEqual(detector.update([Session("老师", "自己发送", 0, "outgoing", False)], rules), [])
        self.assertEqual(len(detector.update([Session("老师", "111", 1, "16:30")], rules)), 1)
        self.assertEqual(len(detector.update([Session("老师", "111", 2, "16:30")], rules)), 1)
        self.assertEqual(len(detector.update([Session("老师", "111", 2, "16:31")], rules)), 1)

    def test_legacy_focus_config_migrates_to_single_mode(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"strict_focus":true}', encoding="utf-8")
            config = Config.load(path)
            self.assertEqual(config.mode, "strict")
            config.save(path)
            self.assertNotIn("strict_focus", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
