"""Read-only database adapter for the tray app; no GUI/OCR imports."""
import importlib
import importlib.metadata
import re
import sys
import types
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from core import Message, Session


def load_database_module():
    # The upstream __init__ eagerly imports GUI/OCR modules. Load only db and
    # its logger/param dependencies using a namespace package in this process.
    if "wechatauto" not in sys.modules:
        dist = importlib.metadata.distribution("wechatauto-replica")
        package = types.ModuleType("wechatauto")
        package.__path__ = [str(dist.locate_file("wechatauto"))]
        sys.modules["wechatauto"] = package
    param = importlib.import_module("wechatauto.param")
    param.WxParam.ENABLE_FILE_LOGGER = False
    return importlib.import_module("wechatauto.db")


def resolve_rule(db, rule):
    name = rule["name"].strip()
    if name in ("文件传输助手", "filehelper"):
        return [("filehelper", "文件传输助手")]
    if rule.get("mode", "exact") == "exact" and (name.startswith("wxid_") or name.endswith("@chatroom")):
        return [(name, db.get_nickname(name))]
    hits = db.search_contact(name)
    if len(hits) >= 50:
        raise ValueError(f"名称 {name!r} 搜索结果过多，请缩小范围或使用 wxid/群号")
    if rule.get("mode", "exact") == "exact":
        hits = [h for h in hits if name in
                (h["username"], h.get("remark"), h.get("nick_name"))]
    else:
        hits = [h for h in hits if any(name in (h.get(k) or "")
                for k in ("username", "remark", "nick_name"))]
    unique = {h["username"]: (h.get("remark") or h.get("nick_name") or name)
              for h in hits}
    if not unique:
        raise ValueError(f"白名单 {name!r} 未找到，请检查备注名/群名")
    if rule.get("mode", "exact") == "exact" and len(unique) != 1:
        raise ValueError(f"白名单 {name!r} 有重名，请使用准确 wxid/群号")
    return list(unique.items())


class DatabaseMonitor:
    backend = "本地数据库只读监听"

    def __init__(self):
        self.db = load_database_module().WeChatDB()
        required = [rel for rel, path, _ in self.db._db_files
                    if Path(path).name == "contact.db" or Path(path).name.startswith("message_")]
        if not required or any(rel in self.db.unkeyed for rel in required):
            raise RuntimeError("联系人或消息数据库密钥不完整，请确认微信已登录且权限一致")
        self.self_username = re.sub(r"_\w{4}$", "", self.db.account)
        self.targets = {}
        self.watermarks = {}
        self.errors = []
        self.rules = None

    def configure(self, rules, reset=False):
        enabled = tuple(r for r in rules if r.enabled)
        if enabled == self.rules and not reset and not self.errors:
            return
        targets, errors = {}, []
        for rule in enabled:
            try:
                targets.update(resolve_rule(self.db, asdict(rule)))
            except ValueError as exc:
                errors.append(str(exc))
        # Preserve existing targets' watermarks for unrelated settings changes.
        # Enabling a new target or resuming skips its pre-existing history.
        watermarks = {}
        for user in targets:
            if user in self.watermarks and not reset:
                watermarks[user] = self.watermarks[user]
            else:
                latest = self.db.get_messages(user, limit=1)
                watermarks[user] = latest[0]["sort_seq"] if latest else 0
        self.targets, self.watermarks = targets, watermarks
        self.errors, self.rules = errors, enabled

    def poll(self, emit):
        for user, display in self.targets.items():
            rows = self.db.get_new_messages(user, since_seq=self.watermarks[user])
            for row in rows:
                sender = row.get("sender_username", "")
                # Phone -> Filehelper sync is useful and explicitly whitelisted.
                outgoing = sender == self.self_username and user != "filehelper"
                if not outgoing and row.get("type") != "系统消息":
                    body = str(row.get("content") or f"[{row.get('type', '消息')}]")
                    if body.lstrip().startswith(("<?xml", "<msg>")):
                        body = f"[{row.get('type', '非文本消息')}]"
                    stamp = datetime.fromtimestamp(row["create_time"]).strftime("%H:%M:%S")
                    emit(Message(display, body[:500], stamp))
                self.watermarks[user] = max(self.watermarks[user], row["sort_seq"])

    def sessions(self):
        return [Session(display, "", 0) for display in self.targets.values()]

    def status(self):
        text = f"{self.backend} · 已读取 {len(self.targets)} 个通知对象；微信可正常收进托盘。"
        if self.errors:
            text += "\n部分白名单未找到或无法绑定：" + "；".join(self.errors)
        return text

