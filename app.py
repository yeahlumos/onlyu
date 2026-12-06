"""Local Windows tray application. Run with python app.py."""
import argparse
from pathlib import Path
import queue
import sys
import threading
import json
import time
from datetime import datetime

from core import Config

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="消息白名单提醒器")
    parser.add_argument("--diagnose", action="store_true", help="检查本地数据库和白名单，不显示消息正文")
    parser.add_argument("--restore", action="store_true", help="恢复专注模式保存的微信窗口位置")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("仅支持 Windows")

    from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal, QLockFile
    from PyQt6.QtGui import QAction, QActionGroup, QIcon
    from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon
    from focus import BackgroundWeChat
    from db_monitor import DatabaseMonitor

    if args.diagnose:
        try:
            monitor = DatabaseMonitor()
            monitor.configure(Config.load(ROOT / "config.json").whitelist)
            print(monitor.status())
            return 1 if monitor.errors else 0
        except Exception as error:
            print("诊断失败:", type(error).__name__, str(error))
            return 1

    application = QApplication(sys.argv[:1])
    application.setQuitOnLastWindowClosed(False)
    lock = QLockFile(str(ROOT / ".onlyu.lock"))
    if not lock.tryLock(100):
        QMessageBox.warning(None, "消息提醒器", "程序已在运行，请从系统托盘打开；恢复窗口前请先退出已有实例。")
        return 1
    focus = BackgroundWeChat(ROOT / "window-state.json")
    if args.restore:
        try:
            focus.shutdown()
        except Exception as error:
            print("恢复失败:", error)
            return 1
        return 0
    try:
        config = Config.load(ROOT / "config.json")
        config.mode = "paused"  # Each launch starts quietly, including Windows login.
        config.save(ROOT / "config.json")
    except Exception as error:
        QMessageBox.critical(None, "配置无法读取", str(error))
        return 1
    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(None, "无法启动", "当前会话没有可用的系统托盘。")
        return 1

    class Bridge(QObject):
        message = pyqtSignal(object)
        status = pyqtSignal(str)
        sessions = pyqtSignal(object)

    bridge = Bridge()
    stop = threading.Event()
    wake = threading.Event()
    commands = queue.Queue()

    def monitor_loop():
        current = config
        monitor = None
        was_paused = current.mode == "paused"
        emitted_alerts = 0
        last_status = None
        last_health = 0.0
        last_sessions = None
        while not stop.is_set():
            wake.clear()
            resume = False
            try:
                while True:
                    command, value = commands.get_nowait()
                    if command == "config":
                        resume = resume or (current.mode == "paused" and value.mode != "paused")
                        current = value
            except queue.Empty:
                pass
            paused = current.mode == "paused"
            scan_ok = False
            matched = 0
            try:
                if paused:
                    status = "已暂停；恢复时会重新建立基线"
                else:
                    if monitor is None:
                        bridge.status.emit("正在连接本地数据库…")
                        monitor = DatabaseMonitor()
                    monitor.configure(current.whitelist, reset=resume or was_paused)
                    # Forward only metadata needed by the existing UI. Old
                    # history is neither displayed nor written to application logs.
                    sessions = monitor.sessions()
                    if sessions != last_sessions:
                        bridge.sessions.emit(sessions)
                        last_sessions = sessions
                    def emit(message):
                        nonlocal emitted_alerts
                        if not stop.is_set():
                            bridge.message.emit((message, current.whitelist))
                            emitted_alerts += 1
                    monitor.poll(emit)
                    scan_ok = True
                    successful_scans[0] += 1
                    matched = len(monitor.targets)
                    status = monitor.status()
                    was_paused = False
            except Exception as error:
                status = f"数据库读取失败（{type(error).__name__}）：{error}；请确认微信已登录，稍后自动重试"
            if paused:
                was_paused = True
            status_changed = status != last_status
            if status_changed:
                bridge.status.emit(status)
                last_status = status
            if status_changed or time.monotonic() - last_health >= 30:
                try:
                    health = {"heartbeat": datetime.now().astimezone().isoformat(),
                              "paused": paused, "window_ready": scan_ok,
                              "panel_visible": panel_visible.is_set(),
                              "last_scan_ok": scan_ok, "matched_contacts": matched,
                              "emitted_alerts": emitted_alerts,
                              "backend": DatabaseMonitor.backend,
                              "successful_scans": successful_scans[0]}
                    health_path = ROOT / "runtime-status.json"
                    temporary = health_path.with_suffix(".tmp")
                    temporary.write_text(json.dumps(health, ensure_ascii=False), encoding="utf-8")
                    temporary.replace(health_path)
                    last_health = time.monotonic()
                except OSError:
                    pass
            wake.wait(None if paused else current.poll_seconds if monitor is not None else 10)

    from ui import FloatingToast, TrayPopover
    window = TrayPopover(config, ROOT / "config.json", focus)
    card = FloatingToast(lambda: window.config)
    panel_visible = threading.Event()
    successful_scans = [0]
    def queue_config(config):
        commands.put(("config", config))
        wake.set()
    window.configuration_changed.connect(queue_config)
    window.visibility_changed.connect(lambda visible: panel_visible.set() if visible else panel_visible.clear())
    def present_message(payload):
        message, rules = payload
        if window.config.mode != "paused" and window.config.whitelist == rules:
            card.present(message)
    bridge.message.connect(present_message)
    bridge.status.connect(window.set_status)
    bridge.sessions.connect(window.set_sessions)
    resources = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    icon = QIcon(str(resources / "assets" / "onlyu.ico"))
    application.setWindowIcon(icon)
    tray = QSystemTrayIcon(icon, application)
    tray.setToolTip("消息白名单提醒器")
    bridge.status.connect(lambda text: tray.setToolTip("消息白名单提醒器\n" + text[:180]))
    menu = QMenu()
    open_action = menu.addAction("打开配置")

    def open_settings():
        window.present(tray.geometry())

    open_action.triggered.connect(open_settings)
    import startup
    launch_action = menu.addAction("开机自启")
    launch_action.setCheckable(True)
    launch_action.triggered.connect(window.set_autostart)
    def sync_startup():
        try:
            launch_action.setChecked(startup.is_enabled())
        except OSError:
            launch_action.setChecked(False)
    menu.aboutToShow.connect(sync_startup)
    modes = menu.addMenu("提醒模式")
    mode_group = QActionGroup(application)
    mode_group.setExclusive(True)
    mode_actions = {}
    for text, value in (("普通提醒", "normal"), ("严格专注", "strict"), ("暂停提醒", "paused")):
        action = QAction(text, mode_group)
        action.setCheckable(True)
        action.setChecked(config.mode == value)
        action.triggered.connect(lambda _, value=value: window.commit(mode=value))
        modes.addAction(action)
        mode_actions[value] = action

    def apply_config(new_config):
        try:
            focus.set_mode(new_config.mode)
        except Exception as error:
            window.set_status(f"模式切换失败：{error}")
        mode_actions[new_config.mode].setChecked(True)

    window.configuration_changed.connect(apply_config)
    focus.shutdown()  # Recover a window left parked by an older version.
    apply_config(config)
    open_wechat_action = menu.addAction("打开微信", window.open_wechat)
    open_wechat_action.setVisible(config.mode != "strict")
    window.configuration_changed.connect(lambda config: open_wechat_action.setVisible(config.mode != "strict"))

    def maintain_window():
        try:
            focus.maintain()
        except Exception as error:
            focus.ready = False
            # Put the actual failure in the tray even while the panel is hidden.
            text = f"严格专注窗口管理失败：{error}"
            window.set_status(text)
            tray.setToolTip("消息白名单提醒器\n" + text[:180])

    window_timer = QTimer(application)
    window_timer.setInterval(350)
    window_timer.timeout.connect(maintain_window)
    def update_window_timer(config):
        if config.mode == "strict":
            maintain_window()
            window_timer.start()
        else:
            window_timer.stop()
    window.configuration_changed.connect(update_window_timer)
    update_window_timer(config)

    def quit_app():
        try:
            focus.shutdown()
        except Exception as error:
            QMessageBox.warning(window, "恢复失败", f"{error}\n请先手动恢复微信窗口，再退出。")
            return
        card.shutdown()
        application.quit()

    menu.addAction("退出", quit_app)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: open_settings()
                           if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
    tray.show()
    worker = threading.Thread(target=monitor_loop, name="wechat-monitor", daemon=True)
    worker.start()

    def cleanup():
        stop.set()
        wake.set()
        window_timer.stop()
        card.shutdown()
        try:
            focus.shutdown()
        except Exception:
            # Recovery state is preserved for app.py --restore after a forced shutdown.
            pass

    application.aboutToQuit.connect(cleanup)
    # Start unobtrusively in the tray; opening or hiding the panel never pauses.
    result = application.exec()
    stop.set()
    worker.join(timeout=5)
    lock.unlock()
    return result


if __name__ == "__main__":
    sys.exit(main())
