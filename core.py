"""Configuration and unread-session change detection, independent of Windows."""
from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class Rule:
    name: str
    mode: str = "exact"
    enabled: bool = True

    def matches(self, name: str) -> bool:
        return self.enabled and (self.name == name if self.mode == "exact" else self.name in name)


@dataclass
class Config:
    whitelist: list[Rule] = field(default_factory=list)
    poll_seconds: float = 1.5
    popup_seconds: int = 4
    sound: bool = False
    mode: str = "paused"
    session_list_names: list[str] = field(default_factory=lambda: ["会话", "会话列表", "Sessions"])
    # The unread badge must be exposed in the UIA name of the session row.
    unread_regex: str = r"(?:\[)?(?P<count>\d+)\+?(?:\])?\s*条(?:新|未读)?消息"

    def validate(self):
        if sum(rule.enabled for rule in self.whitelist) > 5:
            raise ValueError("最多同时开启 5 个通知对象；其余联系人可保留为静默")
        for rule in self.whitelist:
            if not isinstance(rule.name, str) or not rule.name.strip() or len(rule.name) > 100:
                raise ValueError("白名单名称须为 1 至 100 个字符")
            if rule.mode not in ("exact", "contains"):
                raise ValueError("匹配方式只支持 exact 或 contains")
            if type(rule.enabled) is not bool:
                raise ValueError("enabled 必须是布尔值")
        if type(self.poll_seconds) not in (int, float) or not 0.8 <= self.poll_seconds <= 10:
            raise ValueError("轮询间隔须在 0.8 至 10 秒之间")
        if type(self.popup_seconds) is not int or not 3 <= self.popup_seconds <= 5:
            raise ValueError("提醒时长须在 3 至 5 秒之间")
        if type(self.sound) is not bool:
            raise ValueError("sound 必须是布尔值")
        if self.mode not in ("normal", "strict", "paused"):
            raise ValueError("mode 须为 normal、strict 或 paused")
        if (not isinstance(self.session_list_names, list) or not self.session_list_names
                or not all(isinstance(n, str) and n.strip() for n in self.session_list_names)):
            raise ValueError("session_list_names 须为非空名称数组")
        if not isinstance(self.unread_regex, str) or len(self.unread_regex) > 500:
            raise ValueError("未读正则须为不超过 500 字符的文本")
        pattern = re.compile(self.unread_regex)
        if "count" not in pattern.groupindex:
            raise ValueError("未读正则必须包含 (?P<count>...) 命名组")

    @classmethod
    def load(cls, path: Path):
        if not path.exists():
            config = cls()
            config.save(path)
            return config
        data = json.loads(path.read_text(encoding="utf-8"))
        legacy_strict = data.pop("strict_focus", False)
        data.setdefault("mode", "strict" if legacy_strict is True else "paused")
        data["whitelist"] = [Rule(**r) for r in data.get("whitelist", [])]
        config = cls(**data)
        config.validate()
        return config

    def save(self, path: Path):
        self.validate()
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)


@dataclass(frozen=True)
class Session:
    name: str
    preview: str
    unread: int
    activity: str = ""
    incoming_visible: bool = False


@dataclass(frozen=True)
class Message:
    sender: str
    preview: str
    time: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


def parse_session(raw: str, unread_regex: str) -> Session | None:
    """Conservative adapter for newline-separated UIA session row names."""
    lines = [s.strip() for s in raw.splitlines() if s.strip()]
    if not lines:
        return None
    badge = re.compile(unread_regex)
    # Do not interpret a phrase inside the message preview as an unread badge.
    matches = list(badge.finditer(lines[0]))
    matches.extend(m for line in lines[1:] if (m := badge.fullmatch(line)))
    # A row without an exposed badge cannot provide a reliable unread count.
    count = max((int(m["count"]) for m in matches), default=0)
    title = badge.sub("", lines[0]).strip()
    if not title:
        return None
    preview = [line for line in lines[1:] if not badge.fullmatch(line)
               and not re.fullmatch(r"(?:\d{1,2}:\d{2}|昨天|星期[一二三四五六日天])", line)]
    return Session(title, " · ".join(preview)[:300], count)


class Detector:
    def __init__(self):
        self.previous: dict[str, Session] = {}
        self.initialized = False

    def update(self, sessions: list[Session], rules: list[Rule]) -> list[Message]:
        current = {s.name: s for s in sessions}
        messages = []
        if self.initialized:
            for session in sessions:
                old = self.previous.get(session.name)
                changed = old is None or session.unread > old.unread or (
                    session.unread == old.unread and (session.preview != old.preview or
                    (session.activity and session.activity != old.activity)))
                selected_changed = old is not None and session.incoming_visible and (
                    session.activity != old.activity or session.preview != old.preview)
                if ((session.unread > 0 and changed) or selected_changed) and any(r.matches(session.name) for r in rules):
                    messages.append(Message(session.name, session.preview or "收到新消息（无摘要）"))
        # Keep off-viewport rows to avoid re-alerting just because of scrolling.
        self.previous.update(current)
        self.initialized = True
        return messages
