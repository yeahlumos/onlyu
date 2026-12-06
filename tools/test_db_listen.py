"""Database-only whitelist probe. Never opens, hides, or controls WeChat windows."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sys
import threading
from datetime import datetime


from db_monitor import load_database_module, resolve_rule


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查数据库和白名单")
    parser.add_argument("--seconds", type=float, default=0, help="测试时长；默认持续监听")
    parser.add_argument("--include-self", action="store_true", help="也打印自己发送的消息")
    parser.add_argument("--config", type=Path, default=Path(__file__).resolve().parent.parent / "config.json")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    rules = [r for r in config["whitelist"] if r.get("enabled", True)
             and r.get("platform", "wechat") == "wechat"]
    if not rules:
        raise ValueError("没有启用的微信白名单")
    module = load_database_module()
    print("正在进行只读数据库体检（首次提取密钥可能需要等待）…", flush=True)
    db = module.WeChatDB()
    available = len(db._db_files) - len(db.unkeyed)
    print(f"数据库密钥校验：{available}/{len(db._db_files)} 可用", flush=True)
    required = [rel for rel, path, _ in db._db_files
                if Path(path).name == "contact.db" or Path(path).name.startswith("message_")]
    if not required or any(rel in db.unkeyed for rel in required):
        raise RuntimeError("联系人/消息数据库密钥不完整，不能开始可靠监听")
    targets = {}
    for rule in rules:
        targets.update(resolve_rule(db, rule))
    listener = module.Listener(db, interval=2.0, watermark_file="")
    count = 0
    lock = threading.Lock()
    # The account folder appends a storage suffix to the logged-in username.
    self_username = re.sub(r"_\w{4}$", "", db.account)

    def on_message(message, _listener):
        nonlocal count
        user = message["username"]
        sender = message.get("sender_username", "")
        # Filehelper messages sent on the phone can be self-synchronised: keep
        # them for this test; normal chats exclude known outgoing messages.
        if sender == self_username and user != "filehelper" and not args.include_self:
            return
        body = str(message.get("content") or f"[{message.get('type', '消息')}]")
        body = " ".join(body.split())[:500]
        stamp = datetime.fromtimestamp(message["create_time"]).strftime("%H:%M:%S")
        with lock:
            count += 1
            print(f"{stamp} [{targets[user]}] {body}", flush=True)

    for username, display in targets.items():
        listener.add_listener(username, on_message)
        print(f"已绑定 [{display}]，已建立历史消息基线", flush=True)
    if args.check:
        print("体检通过。尚未验证收到新消息。", flush=True)
        return
    print("监听已就绪：请将微信正常收进托盘，再用手机发送消息。Ctrl+C 停止。", flush=True)
    listener.start()
    try:
        if args.seconds:
            threading.Event().wait(args.seconds)
        else:
            while True:
                threading.Event().wait(1)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
        print(f"监听结束，本次捕获 {count} 条白名单消息。", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"验证失败：{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
