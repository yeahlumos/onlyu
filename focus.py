"""Strict focus window guard and recovery of legacy window placements."""
import json
from pathlib import Path

import win32con
import win32gui
import win32process

def wechat_window() -> int:
    candidates = []

    def visit(hwnd, _):
        title = win32gui.GetWindowText(hwnd)
        cls = win32gui.GetClassName(hwnd)
        if title in ("微信", "WeChat", "Weixin") and (
                cls.startswith("WeChatMainWndForPC") or cls.startswith("Qt")):
            rect = win32gui.GetWindowRect(hwnd)
            if cls.startswith("Qt") and ("QWindowIcon" not in cls or
                    (not win32gui.IsIconic(hwnd) and rect[2] - rect[0] < 300)):
                return
            candidates.append(hwnd)

    win32gui.EnumWindows(visit, None)
    if not candidates:
        raise RuntimeError("未找到微信主窗口，请登录微信并打开聊天列表")
    return max(candidates, key=lambda h: (
        win32gui.IsWindowVisible(h),
        (win32gui.GetWindowRect(h)[2] - win32gui.GetWindowRect(h)[0])
        * (win32gui.GetWindowRect(h)[3] - win32gui.GetWindowRect(h)[1])))



class FocusWindow:
    def __init__(self, state_path: Path):
        self.path = state_path

    @property
    def active(self):
        return self.path.exists()

    def restore(self, for_user=False):
        if not self.active:
            return
        state = json.loads(self.path.read_text(encoding="utf-8"))
        hwnd = state["hwnd"]
        if win32gui.IsWindow(hwnd):
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid != state["pid"] or win32gui.GetClassName(hwnd) != state["class"]:
                raise RuntimeError("窗口标识已变更，未操作该窗口；请重启微信后删除 window-state.json")
            p = state["placement"]
            if "exstyle" in state:
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, state["exstyle"])
            command = win32con.SW_SHOWNOACTIVATE if for_user else p[1]
            win32gui.SetWindowPlacement(hwnd, (p[0], command, tuple(p[2]), tuple(p[3]), tuple(p[4])))
            if not for_user and not state.get("visible", True):
                win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
            win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                  win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER
                                  | win32con.SWP_NOACTIVATE | win32con.SWP_FRAMECHANGED)
        self.path.unlink()


class BackgroundWeChat:
    """Strict-mode window guard. Database monitoring needs no window changes."""
    def __init__(self, state_path: Path):
        self.window = FocusWindow(state_path)  # Recovery of legacy parked windows.
        self.active = False
        self.strict = False
        self.paused = False
        self.ready = True
        self.hidden_window = None

    def shutdown(self):
        self.active = self.strict = False
        self.window.restore()
        self.hidden_window = None

    def open_wechat(self):
        if self.strict:
            raise RuntimeError("严格专注中，请先切换到普通提醒")
        hwnd = wechat_window()
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNORMAL)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass

    def set_mode(self, mode):
        self.strict = self.active = mode == "strict"
        self.paused = mode == "paused"
        if not self.strict:
            self.hidden_window = None

    def maintain(self):
        if not self.strict:
            return
        # Only strict focus suppresses the main window; never move it or
        # change its transparency/styles. The tray icon remains usable later.
        try:
            hwnd = wechat_window()
        except RuntimeError:
            return  # WeChat may not be running yet.
        if win32gui.IsWindowVisible(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
            self.hidden_window = hwnd
