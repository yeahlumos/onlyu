"""Two compact, local Qt surfaces: tray popover and non-activating toast."""
import ctypes
from ctypes import wintypes
from dataclasses import replace

from PyQt6.QtCore import (Qt, QTimer, QPoint, QPropertyAnimation, pyqtSignal, QEvent, QPointF)
from PyQt6.QtGui import QColor, QCursor, QPainter, QPixmap, QPolygonF
from PyQt6.QtWidgets import (QApplication, QWidget, QFrame, QVBoxLayout, QHBoxLayout,
                            QLabel, QPushButton, QLineEdit, QScrollArea, QGraphicsDropShadowEffect,
                            QGraphicsOpacityEffect, QMenu, QComboBox)

from core import Rule

STYLE = """
QWidget {font-family:'Microsoft YaHei UI','Segoe UI'; font-size:12px; color:#f1f5f9;}
QFrame#surface {background:rgba(1,47,72,225); border:1px solid rgba(255,255,255,30); border-radius:14px;}
QLabel {background:transparent; border:0;}
QPushButton {background:transparent; border:0; border-radius:6px; padding:3px; color:#94a3b8;}
QPushButton:hover {background:rgba(255,255,255,16); color:#f1f5f9;}
QPushButton:checked {background:#be1420; color:#f1f5f9;}
QLineEdit {background:rgba(0,16,29,90); border:1px solid rgba(255,255,255,26); border-radius:8px; padding:8px; font-size:11px;}
QLineEdit:focus {border-color:rgba(190,20,32,170);}
QComboBox {background:#173d52;border:1px solid #456071;border-radius:6px;padding:5px;font-size:11px;}
QComboBox QAbstractItemView {background:#073349;color:#f1f5f9;selection-background-color:#be1420;}

QScrollArea {background:transparent; border:0;}
QScrollBar:vertical {background:transparent; width:4px;}
QScrollBar::handle:vertical {background:rgba(148,163,184,70); border-radius:2px; min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none;}
QMenu {background:#073349; color:#f1f5f9; border:1px solid #345064; padding:5px;}
QMenu::item {padding:7px 18px; border-radius:4px;}
QMenu::item:selected {background:#25495e;}
"""


def label(text, size=12, color="#f1f5f9", bold=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setStyleSheet(f"font-size:{size}px;color:{color};font-weight:{600 if bold else 400};")
    return widget


def button(text, width=24):
    widget = QPushButton(text)
    widget.setFixedSize(width, 26)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def wechat_icon():
    """Two chat bubbles, drawn at high resolution for sharp small icons."""
    pixmap = QPixmap(72, 72)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#07c160"))
    painter.drawEllipse(3, 8, 46, 36)
    painter.drawPolygon(QPolygonF([QPointF(10, 35), QPointF(8, 47), QPointF(23, 40)]))
    painter.setBrush(QColor("#f1f5f9"))
    painter.drawEllipse(20, 20, 4, 4)
    painter.drawEllipse(34, 20, 4, 4)
    painter.setBrush(QColor("#f1f5f9"))
    painter.drawEllipse(28, 29, 40, 32)
    painter.drawPolygon(QPolygonF([QPointF(54, 56), QPointF(64, 65), QPointF(62, 50)]))
    painter.setBrush(QColor("#07a653"))
    painter.drawEllipse(38, 40, 4, 4)
    painter.drawEllipse(52, 40, 4, 4)
    painter.end()
    widget = QLabel()
    widget.setFixedSize(20, 22)
    widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    widget.setPixmap(pixmap.scaled(20, 20, Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation))
    widget.setAccessibleName("微信")
    widget.setToolTip("微信")
    return widget


class GlassWindow(QWidget):
    def __init__(self, width, height, toast=False):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if toast:
            flags |= Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if toast:
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(width + 24, height + 24)
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        self.surface = QFrame()
        self.surface.setObjectName("surface")
        outer.addWidget(self.surface)
        shadow = QGraphicsDropShadowEffect(self.surface)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 10, 22, 100))
        self.surface.setGraphicsEffect(shadow)
        self.native_blur = False
        self.drag_offset = None
        self.dragged = False
        self.install_drag(self.surface)

    def install_drag(self, widget):
        widget.installEventFilter(self)
        for child in widget.findChildren(QLabel):
            child.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint() - self.pos()
        elif event.type() == QEvent.Type.MouseMove and self.drag_offset is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self.move(event.globalPosition().toPoint() - self.drag_offset)
                self.dragged = True
                return True
        elif event.type() == QEvent.Type.MouseButtonRelease:
            self.drag_offset = None
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.enable_blur()

    def enable_blur(self):
        # Windows provides backdrop blur where supported; the tint is a fallback.
        class BlurBehind(ctypes.Structure):
            _fields_ = [("flags", wintypes.DWORD), ("enable", wintypes.BOOL),
                        ("region", wintypes.HRGN), ("transition", wintypes.BOOL)]
        try:
            gdi = ctypes.WinDLL("gdi32")
            gdi.CreateRoundRectRgn.restype = wintypes.HRGN
            ratio = self.devicePixelRatioF()
            region = gdi.CreateRoundRectRgn(int(12 * ratio), int(12 * ratio),
                                          int((self.width() - 12) * ratio), int((self.height() - 12) * ratio),
                                          int(28 * ratio), int(28 * ratio))
            blur = BlurBehind(3, True, region, False)
            dwm = ctypes.WinDLL("dwmapi")
            dwm.DwmEnableBlurBehindWindow.argtypes = [wintypes.HWND, ctypes.POINTER(BlurBehind)]
            try:
                self.native_blur = dwm.DwmEnableBlurBehindWindow(int(self.winId()), ctypes.byref(blur)) == 0
            finally:
                gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
                gdi.DeleteObject(region)
        except (AttributeError, OSError):
            self.native_blur = False


class FloatingToast(GlassWindow):
    """Center-screen acknowledgements. New arrivals queue until confirmed."""
    def __init__(self, config_getter):
        super().__init__(400, 230)
        self.setObjectName("card")
        self.config_getter = config_getter
        self.pending = []
        self.current = None
        self.exiting = False
        layout = QVBoxLayout(self.surface)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(label("●  重要消息", 12, "#ed7777", True))
        header.addStretch()
        self.count = label("", 11, "#94a3b8")
        header.addWidget(self.count)
        layout.addLayout(header)
        self.title = label("", 18, bold=True)
        layout.addWidget(self.title)
        self.body = QLabel()
        self.body.setTextFormat(Qt.TextFormat.PlainText)
        self.body.setWordWrap(True)
        self.body.setStyleSheet("font-size:13px;color:#cbd5e1;")
        layout.addWidget(self.body, 1)
        self.timestamp = label("", 11, "#94a3b8")
        layout.addWidget(self.timestamp)
        self.confirm = QPushButton("确认，已看到")
        self.confirm.setFixedHeight(34)
        self.confirm.setStyleSheet("background:#be1420;color:#f1f5f9;border-radius:8px;font-size:13px;")
        self.confirm.clicked.connect(self.acknowledge)
        layout.addWidget(self.confirm)
        from animation import AnimatedCat
        self.cat = AnimatedCat(self.surface)
        if self.cat.available:
            self.title.setMaximumWidth(250)
            self.body.setContentsMargins(0, 0, 96, 0)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(180)
        self.install_drag(self.surface)

    def showEvent(self, event):
        super().showEvent(event)
        if self.cat.available:
            self.surface.layout().activate()
            self.cat.setGeometry(self.surface.width() - 104, 40, 88,
                                 max(48, min(128, self.confirm.y() - 48)))
            self.cat.show()
            self.cat.raise_()

    def present(self, message):
        self.pending.append(message)
        if self.current is None:
            self.show_next()
        else:
            self.count.setText(f"还有 {len(self.pending)} 条待确认")
            if not self.isVisible():
                self.show()
                self.raise_()
        if self.config_getter().sound:
            import winsound
            winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)

    def show_next(self):
        self.current = self.pending.pop(0)
        message = self.current
        self.title.setText(self.title.fontMetrics().elidedText(
            message.sender, Qt.TextElideMode.ElideRight, 250 if self.cat.available else 350))
        self.title.setToolTip(message.sender if self.title.text() != message.sender else "")
        self.body.setText(message.preview[:300])
        self.timestamp.setText(message.time)
        self.count.setText(f"还有 {len(self.pending)} 条待确认" if self.pending else "待确认")
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.move(screen.availableGeometry().center() - self.rect().center())
        self.setWindowOpacity(0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.fade.stop()
        self.fade.setStartValue(0.)
        self.fade.setEndValue(1.)
        self.fade.start()
        # Avoid an accidental Enter in the previously focused app acknowledging it.
        self.confirm.setAutoDefault(False)
        self.confirm.setDefault(False)

    def acknowledge(self):
        self.current = None
        if self.pending:
            self.show_next()
        else:
            self.fade.stop()
            self.hide()

    def closeEvent(self, event):
        if self.current is not None and not self.exiting:
            event.ignore()
        else:
            event.accept()

    def shutdown(self):
        self.exiting = True
        self.pending.clear()
        self.current = None
        self.hide()


class ContactRow(QFrame):
    def __init__(self, rule, on_toggle, on_delete):
        super().__init__()
        self.setFixedHeight(43)
        self.setStyleSheet("ContactRow {background:rgba(255,255,255,8);border-radius:8px;}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(7, 4, 5, 4)
        layout.setSpacing(5)
        icon = wechat_icon()
        layout.addWidget(icon)
        name = label("")
        name.setMinimumWidth(0)
        name.setText(name.fontMetrics().elidedText(rule.name, Qt.TextElideMode.ElideRight, 94))
        name.setToolTip(rule.name + (" · 关键词匹配" if rule.mode == "contains" else " · 精确匹配"))
        layout.addWidget(name, 1)
        self.toggle = button("通知" if rule.enabled else "静默", 39)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(rule.enabled)
        self.toggle.setStyleSheet("QPushButton {font-size:10px;color:#94a3b8;padding:2px;}"
                                 "QPushButton:checked {background:#be1420;color:#f1f5f9;border-radius:6px;}")
        self.toggle.setToolTip("切换通知 / 静默")
        self.toggle.clicked.connect(on_toggle)
        layout.addWidget(self.toggle)
        self.delete = button("×", 16)
        self.delete.setToolTip("删除联系人")
        self.delete.clicked.connect(on_delete)
        policy = self.delete.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.delete.setSizePolicy(policy)
        self.delete.hide()
        layout.addWidget(self.delete)

    def enterEvent(self, event):
        self.delete.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.delete.hide()
        super().leaveEvent(event)


class TrayPopover(GlassWindow):
    configuration_changed = pyqtSignal(object)
    visibility_changed = pyqtSignal(bool)

    def __init__(self, config, config_path, focus):
        super().__init__(300, 380)
        self.setWindowTitle("消息白名单提醒器")
        self.config, self.config_path, self.focus = config, config_path, focus
        self.last_sessions = []
        self.healthy = False
        self.match_mode = "exact"
        self.setObjectName("popover")
        layout = QVBoxLayout(self.surface)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(10)
        top = QHBoxLayout()
        self.light = label("●", 12, "#94a3b8")
        top.addWidget(self.light)
        top.addWidget(label("OnlyU", 17, bold=True))
        top.addStretch()
        self.mode_select = QComboBox()
        self.mode_select.setObjectName("mode_select")
        for text, value in (("普通提醒", "normal"), ("严格专注", "strict"), ("暂停提醒", "paused")):
            self.mode_select.addItem(text, value)
        self.mode_select.setCurrentIndex(self.mode_select.findData(config.mode))
        self.mode_select.setFixedWidth(105)
        self.mode_select.setToolTip("普通：可以打开微信；严格：限制打开微信；暂停：停止提醒")
        self.mode_select.currentIndexChanged.connect(self.change_mode)
        top.addWidget(self.mode_select)
        layout.addLayout(top)
        self.pulse_effect = QGraphicsOpacityEffect(self.light)
        self.light.setGraphicsEffect(self.pulse_effect)
        self.pulse = QPropertyAnimation(self.pulse_effect, b"opacity", self)
        self.pulse.setDuration(1800)
        self.pulse.setStartValue(.35)
        self.pulse.setKeyValueAt(.5, 1.)
        self.pulse.setEndValue(.35)
        self.pulse.setLoopCount(-1)
        self.status = label("已暂停监听" if config.mode == "paused" else "正在连接微信…", 11, "#94a3b8")
        self.status.setFixedHeight(30)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        caption = QHBoxLayout()
        caption.addWidget(label("提醒名单", 11, "#94a3b8"))
        self.count = label("", 10, "#94a3b8")
        caption.addWidget(self.count)
        caption.addStretch()
        layout.addLayout(caption)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows_widget = QWidget()
        self.rows_widget.setStyleSheet("background:transparent;")
        self.rows = QVBoxLayout(self.rows_widget)
        self.rows.setContentsMargins(0, 0, 3, 0)
        self.rows.setSpacing(6)
        scroll.setWidget(self.rows_widget)
        layout.addWidget(scroll, 1)
        self.render_rules()
        add = QHBoxLayout()
        add.setSpacing(5)
        self.input = QLineEdit()
        self.input.setPlaceholderText("输入精确备注名或群名…")
        self.input.setMaxLength(100)
        self.input.returnPressed.connect(self.add_contact)
        add.addWidget(self.input, 1)
        self.platform = wechat_icon()
        self.platform.setToolTip("微信；QQ 监听尚未接入")
        add.addWidget(self.platform)
        plus = button("+", 26)
        plus.setStyleSheet("background:#be1420;color:#f1f5f9;font-size:20px;")
        plus.setAccessibleName("添加联系人")
        plus.clicked.connect(self.add_contact)
        add.addWidget(plus)
        layout.addLayout(add)
        footer = QHBoxLayout()
        footer.addWidget(label("只让重要消息打扰你", 10, "#94a3b8"))
        footer.addStretch()
        more = button("···", 21)
        more.clicked.connect(self.options_menu)
        footer.addWidget(more)
        layout.addLayout(footer)
        self.install_drag(self.surface)

    def commit(self, rules=None, **changes):
        new = replace(self.config, whitelist=self.config.whitelist if rules is None else rules, **changes)
        try:
            new.save(self.config_path)
        except (ValueError, OSError) as error:
            self.status.setText(str(error))
            self.status.setToolTip(str(error))
            return False
        self.config = new
        self.mode_select.blockSignals(True)
        self.mode_select.setCurrentIndex(self.mode_select.findData(new.mode))
        self.mode_select.blockSignals(False)
        self.configuration_changed.emit(new)
        self.render_rules()
        return True

    def render_rules(self):
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.contact_rows = []
        for index, rule in enumerate(self.config.whitelist):
            row = ContactRow(rule, lambda checked, i=index: self.set_enabled(i, checked),
                             lambda _, i=index: self.delete_contact(i))
            self.rows.addWidget(row)
            self.contact_rows.append(row)
        if not self.config.whitelist:
            empty = label("还没有提醒对象\n在下方添加重要联系人", 12, "#94a3b8")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.rows.addWidget(empty)
        self.rows.addStretch()
        self.count.setText(f"{sum(r.enabled for r in self.config.whitelist)} / 5")

    def add_contact(self):
        name = self.input.text().strip()
        if not name:
            self.input.setFocus()
            return
        if any(r.name == name and r.mode == self.match_mode for r in self.config.whitelist):
            self.status.setText("这个联系人已经在列表中")
            return
        rule = Rule(name, self.match_mode, sum(r.enabled for r in self.config.whitelist) < 5)
        if self.commit(self.config.whitelist + [rule]):
            self.input.clear()

    def set_enabled(self, index, enabled):
        rules = list(self.config.whitelist)
        rules[index] = replace(rules[index], enabled=enabled)
        if not self.commit(rules):
            self.contact_rows[index].toggle.setChecked(not enabled)

    def delete_contact(self, index):
        self.commit(self.config.whitelist[:index] + self.config.whitelist[index + 1:])

    def change_mode(self, index):
        if not self.commit(mode=self.mode_select.itemData(index)):
            self.mode_select.blockSignals(True)
            self.mode_select.setCurrentIndex(self.mode_select.findData(self.config.mode))
            self.mode_select.blockSignals(False)

    def set_status(self, text):
        unavailable = any(word in text for word in ("失败", "无法", "未找到", "最小化", "未就绪"))
        paused = "已暂停" in text
        unmatched = "匹配通知对象 0 个" in text
        color = "#94a3b8" if paused else "#ed7777" if unavailable else "#d4a44c" if unmatched else "#07c160"
        self.light.setStyleSheet(f"color:{color};font-size:12px;")
        self.healthy = not unavailable and not paused and not unmatched and "已读取" in text
        if self.healthy and self.isVisible():
            if self.pulse.state() != QPropertyAnimation.State.Running:
                self.pulse.start()
        else:
            self.pulse.stop()
            self.pulse_effect.setOpacity(1)
        if "已读取" in text:
            matched = len(self.last_sessions)
            short = f"监听中 · {matched} 个通知对象已识别" if matched else "未绑定提醒对象，请核对名单名称"
            if unavailable:
                short = "部分对象未能绑定，悬停查看原因"
        elif paused:
            short = "已暂停监听"
        else:
            short = text
        self.status.setText(short)
        self.status.setToolTip(text)

    def set_sessions(self, sessions):
        self.last_sessions = sessions

    def options_menu(self):
        menu = QMenu(self)
        import startup
        launch = menu.addAction("开机自启")
        launch.setCheckable(True)
        try:
            launch.setChecked(startup.is_enabled())
        except OSError:
            pass
        launch.triggered.connect(self.set_autostart)
        menu.addSeparator()
        if self.config.mode != "strict":
            menu.addAction("打开微信", self.open_wechat)
            menu.addSeparator()
        sound = menu.addAction("轻量提示音")
        sound.setCheckable(True)
        sound.setChecked(self.config.sound)
        sound.triggered.connect(lambda checked: self.commit(sound=checked))
        mode = menu.addAction("新增时使用关键词匹配")
        mode.setCheckable(True)
        mode.setChecked(self.match_mode == "contains")
        mode.triggered.connect(lambda checked: self.set_match_mode(checked))
        menu.exec(QCursor.pos())

    def set_autostart(self, enabled):
        import startup
        try:
            startup.set_enabled(enabled)
            self.status.setText("已开启开机自启 · 启动后默认暂停" if enabled else "已关闭开机自启")
        except OSError as error:
            self.status.setText(f"开机自启设置失败：{error}")

    def open_wechat(self):
        try:
            self.focus.open_wechat()
            self.hide()
        except Exception as error:
            self.status.setText(str(error))
            self.status.setToolTip(str(error))

    def set_match_mode(self, contains):
        self.match_mode = "contains" if contains else "exact"
        self.input.setPlaceholderText("输入备注名或群名关键词…" if contains else "输入精确备注名或群名…")

    def present(self, tray_rect=None):
        screen = QApplication.screenAt(tray_rect.center()) if tray_rect and not tray_rect.isNull() else None
        screen = screen or QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        rect = screen.availableGeometry()
        x = rect.right() - self.width() - 8
        y = rect.bottom() - self.height() - 8
        if tray_rect and not tray_rect.isNull():
            x = max(rect.left(), min(x, tray_rect.center().x() - self.width() // 2))
            if tray_rect.top() < rect.top():
                y = rect.top() + 8
        if not self.dragged:
            self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.clearFocus()

    def showEvent(self, event):
        super().showEvent(event)
        if self.healthy:
            self.pulse.start()
        self.visibility_changed.emit(True)

    def hideEvent(self, event):
        self.pulse.stop()
        self.visibility_changed.emit(False)
        super().hideEvent(event)

    def changeEvent(self, event):
        from PyQt6.QtCore import QEvent
        if event.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow():
            if QApplication.activePopupWidget() is None:
                QTimer.singleShot(100, self.hide_if_inactive)
        super().changeEvent(event)

    def hide_if_inactive(self):
        if self.drag_offset is None and not self.isActiveWindow() and QApplication.activePopupWidget() is None:
            self.hide()

    def closeEvent(self, event):
        self.hide()
        event.accept()
