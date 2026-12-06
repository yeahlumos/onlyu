"""Database event regression without reading WeChat or sending messages."""
import unittest
from unittest.mock import patch

from core import Rule
from db_monitor import DatabaseMonitor, resolve_rule


def message(seq, text="same text", sender="wxid_friend", kind="文本"):
    return dict(sort_seq=seq, content=text, sender_username=sender,
                type=kind, create_time=1700000000)


class FakeDB:
    account = "wxid_self_abcd"
    _db_files = [("contact/contact.db", "contact.db", None),
                 ("message/message_0.db", "message_0.db", None)]
    unkeyed = []

    def __init__(self):
        self.rows = {"wxid_friend": [message(1)], "filehelper": [],
                     "wxid_noise": [message(1)]}

    def search_contact(self, name):
        return [dict(username="wxid_friend", remark="Friend", nick_name="Nickname")]

    def get_messages(self, user, limit=1):
        return sorted(self.rows[user], key=lambda r: r["sort_seq"], reverse=True)[:limit]

    def get_new_messages(self, user, since_seq):
        return [r for r in self.rows[user] if r["sort_seq"] > since_seq]


class DatabaseMonitorTests(unittest.TestCase):
    def test_baseline_filter_repeated_text_pause_and_rule_changes(self):
        db = FakeDB()
        with patch("db_monitor.load_database_module") as module:
            module.return_value.WeChatDB.return_value = db
            monitor = DatabaseMonitor()
        rules = [Rule("Nickname"), Rule("文件传输助手"), Rule("Muted", enabled=False)]
        monitor.configure(rules)
        received = []
        monitor.poll(received.append)
        self.assertEqual(received, [])  # History is not a new alert.
        db.rows["wxid_friend"] += [message(2), message(3), message(4, sender="wxid_self"),
                                  message(5, kind="系统消息")]
        db.rows["wxid_noise"].append(message(2, "unlisted"))
        db.rows["filehelper"].append(message(1, "phone sync", "wxid_self"))
        monitor.poll(received.append)
        self.assertEqual([m.preview for m in received], ["same text", "same text", "phone sync"])
        self.assertEqual(received[0].sender, "Friend")  # Nickname resolves to remark.
        monitor.configure(rules)  # Saving sound/settings must not drop a new message.
        monitor.poll(received.append)
        self.assertEqual(len(received), 3)
        db.rows["wxid_friend"].append(message(6, "paused history"))
        monitor.configure(rules, reset=True)
        monitor.poll(received.append)
        self.assertEqual(len(received), 3)
        monitor.configure([Rule("文件传输助手")])
        db.rows["wxid_friend"].append(message(7, "disabled"))
        monitor.poll(received.append)
        self.assertEqual(len(received), 3)
        monitor.configure(rules)
        db.rows["wxid_friend"].append(message(8, "new after enable"))
        monitor.poll(received.append)
        self.assertEqual(received[-1].preview, "new after enable")

    def test_unresolved_rule_does_not_disable_valid_target(self):
        db = FakeDB()
        with patch("db_monitor.load_database_module") as module:
            module.return_value.WeChatDB.return_value = db
            monitor = DatabaseMonitor()
        monitor.configure([Rule("Missing"), Rule("文件传输助手")])
        self.assertEqual(list(monitor.targets), ["filehelper"])
        self.assertEqual(len(monitor.errors), 1)
        with patch.object(db, "search_contact", return_value=[
            dict(username="a", remark="Twin"), dict(username="b", remark="Twin")]):
            with self.assertRaises(ValueError):
                resolve_rule(db, {"name": "Twin"})


if __name__ == "__main__":
    unittest.main()
