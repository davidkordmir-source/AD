"""Activation UI and periodic enforcement for the licensed Windows application."""
from datetime import datetime
import json
from html import escape
from pathlib import Path
from PySide6 import QtCore, QtGui, QtWidgets
from licensing import LicenseError
from professional_ui import STYLE


def license_summary(payload):
    expires = payload.get('display_expires_at', payload['expires_at'])
    try:
        duration = 'نامحدود' if expires is None else 'تا \u200e' + datetime.fromtimestamp(expires).strftime('%Y-%m-%d %H:%M') + '\u200e'
    except (ValueError, OSError, OverflowError):
        duration = 'اعتبار زمان‌دار'
    return payload['customer'] + ' — ' + duration


class ActivationDialog(QtWidgets.QDialog):
    def __init__(self, guard, message='', parent=None):
        super().__init__(parent)
        self.guard = guard
        self.setWindowTitle('فعال‌سازی  •  Fast Viewshed Studio Ultra')
        self.setLayoutDirection(QtCore.Qt.RightToLeft)
        self.setStyleSheet(STYLE)
        area = self.screen().availableGeometry()
        self.resize(min(598, area.width() - 30), min(476, area.height() - 70))
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(11)
        brand = QtWidgets.QHBoxLayout()
        icon = QtWidgets.QLabel()
        icon.setPixmap(self.windowIcon().pixmap(QtCore.QSize(42, 42), self.devicePixelRatioF()))
        brand.addWidget(icon)
        name = QtWidgets.QLabel('Fast Viewshed Studio Ultra')
        name.setStyleSheet('font-size:16px;font-weight:600;color:#83e0cf')
        brand.addWidget(name)
        brand.addStretch()
        mark = QtWidgets.QLabel('مجوز آفلاین')
        mark.setStyleSheet('color:#c1d4dc')
        brand.addWidget(mark)
        layout.addLayout(brand)
        title = QtWidgets.QLabel('فعال‌سازی برای این دستگاه')
        title.setObjectName('title')
        layout.addWidget(title)
        text = QtWidgets.QLabel('اگر فایل مجوز را دارید، آن را از دکمهٔ ورود انتخاب کنید. در غیر این صورت درخواست این دستگاه را ذخیره و خصوصی برای صادرکننده بفرستید. ورود دوبارهٔ همان فایل مدت مجوز را تمدید نمی‌کند.')
        text.setWordWrap(True)
        layout.addWidget(text)
        identity = QtWidgets.QLineEdit(guard.device)
        identity.setReadOnly(True)
        identity.setAccessibleName('شناسهٔ همین دستگاه')
        identity.setLayoutDirection(QtCore.Qt.LeftToRight)
        layout.addWidget(identity)
        self.message = QtWidgets.QLabel(message)
        self.message.setWordWrap(True)
        self.message.setTextFormat(QtCore.Qt.PlainText)
        self.message.setAccessibleName('وضعیت فعال‌سازی')
        layout.addWidget(self.message)
        save = QtWidgets.QPushButton('ذخیرهٔ درخواست فعال‌سازی…')
        save.clicked.connect(self.save_request)
        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(save)
        copy = QtWidgets.QPushButton('کپی شناسهٔ دستگاه')
        copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(guard.device))
        actions.addWidget(copy)
        layout.addLayout(actions)
        activate = QtWidgets.QPushButton('وارد کردن فایل لایسنس جدید…')
        activate.setAccessibleName('وارد کردن فایل لایسنس جدید')
        self.import_button = activate
        activate.setObjectName('run')
        activate.clicked.connect(self.choose_license)
        activate.setMinimumHeight(44)
        activate.setDefault(True)
        layout.addWidget(activate)
        close = QtWidgets.QPushButton('خروج')
        close.clicked.connect(self.reject)
        layout.addWidget(close)

    def save_request(self):
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'ذخیرهٔ درخواست', 'FastViewshed.fvrequest', 'Activation request (*.fvrequest)')
        if filename:
            self.export_request(filename)

    def export_request(self, filename):
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix('.fvrequest')
            if path.exists():
                self.message.setText('نام این درخواست قبلاً استفاده شده است. نام دیگری انتخاب کنید.')
                return False
        if path.suffix.casefold() != '.fvrequest' or path.is_symlink():
            self.message.setText('نام فایل درخواست باید به .fvrequest ختم شود.')
            return False
        stream = QtCore.QSaveFile(str(path))
        stream.setDirectWriteFallback(False)
        try:
            payload = json.dumps(self.guard.request(), indent=2).encode('utf-8')
            if not stream.open(QtCore.QIODevice.WriteOnly) or stream.write(payload) != len(payload) or not stream.commit():
                raise OSError()
        except (OSError, LicenseError):
            stream.cancelWriting()
            self.message.setText('درخواست ذخیره نشد. یک پوشهٔ محلی با دسترسی نوشتن انتخاب کنید.')
            return False
        self.message.setText('درخواست ذخیره شد. آن را به‌صورت خصوصی برای صادرکننده بفرستید.')
        return True

    def choose_license(self):
        filename, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'فایل لایسنس', '', 'Fast Viewshed license (*.fvlicense)')
        if filename:
            self.import_license(filename)

    def import_license(self, filename):
        if Path(filename).suffix.casefold() != '.fvlicense':
            self.message.setText('فایل مجوز با پسوند .fvlicense را انتخاب کنید. درخواست دستگاه، مجوز نیست.')
            return False
        try:
            payload = self.guard.activate(filename)
            self.message.setText('فعال شد: ' + license_summary(payload))
            self.accept()
            return True
        except (OSError, LicenseError, RecursionError, UnicodeError) as exc:
            self.message.setText(str(exc) if isinstance(exc, LicenseError)
                                 else 'خواندن فایل مجوز ممکن نیست. فایل و دسترسی پوشه را بررسی کنید.')
            return False


def enforce_runtime_license(window, guard):
    window.license_guard = guard
    window._license_exit_requested = False
    window._license_check_busy = False
    window.license_label.setTextFormat(QtCore.Qt.PlainText)
    window.license_label.setAlignment(QtCore.Qt.AlignCenter)
    window.license_label.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)

    class ResponsiveStatus(QtCore.QObject):
        def update(self):
            header = window.header
            badge = window.license_label
            wide = getattr(window, '_license_caption', '')
            if not wide:
                return
            # Keep the action reachable on smaller windows and show the
            # complete date in its tooltip even if only a short badge fits.
            actions = getattr(window, 'header_actions', header.layout())
            if hasattr(window, 'header_brand'):
                for button in window.workspace_buttons:
                    # The translated text can be wider than Qt's initial minimum
                    # before the inherited style and font have been polished.
                    natural = max(button.sizeHint().width(),
                                  button.fontMetrics().horizontalAdvance(button.text()) + 20)
                    if button.minimumWidth() != natural:
                        button.setMinimumWidth(natural)
                title = window.header_brand.sizeHint().width()
                needed = sum(max(item.minimumSize().width(), item.sizeHint().width())
                             for i in range(actions.count()) for item in [actions.itemAt(i)]
                             if item.widget() is not badge)
                needed += 40 + actions.spacing() * (actions.count() - 1)
                available = header.width() - needed
                layout = header.layout()
                stacked = available - title < max(128, badge.fontMetrics().horizontalAdvance(wide) + 20)
                direction = (QtWidgets.QBoxLayout.TopToBottom if stacked else QtWidgets.QBoxLayout.LeftToRight)
                if layout.direction() != direction:
                    layout.setDirection(direction)
                    header.updateGeometry()
                if not stacked:
                    available -= title
            else:
                available = header.width() - actions.sizeHint().width()
                if not badge.isHidden():
                    available += badge.sizeHint().width() + actions.spacing()
            text = wide if available >= badge.fontMetrics().horizontalAdvance(wide) + 22 else '●  فعال'
            badge.setText(text)
            minimum = badge.fontMetrics().horizontalAdvance(text) + 14
            if badge.minimumWidth() != minimum:
                badge.setMinimumWidth(minimum)
            badge.setVisible(available >= minimum + 4)

        def eventFilter(self, sender, event):
            if event.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show, QtCore.QEvent.FontChange):
                QtCore.QTimer.singleShot(0, self.update)
            return False
    window._license_caption = ''
    window._license_style = ResponsiveStatus(window)
    window.header.installEventFilter(window._license_style)

    def show_status(payload):
        status = license_summary(payload)
        window.license_label.setToolTip('<span>' + escape(status) + '</span>')
        window.license_label.setAccessibleName(status)
        window._license_caption = '●  ' + status.rsplit(' — ', 1)[-1]
        window.license_management.setToolTip('تغییر مجوز این دستگاه  (Ctrl+Shift+L)\n' +
                                               status.rsplit(' — ', 1)[-1])
        window._license_style.update()
    window.show_license_status = show_status
    timer = QtCore.QTimer(window)
    timer.setInterval(15000)

    def request_activation(message):
        window._license_check_busy = True
        timer.stop()
        window.cancel_event.set()
        window.centralWidget().setEnabled(False)
        window._license_caption = ''
        window.license_management.setToolTip('فعال‌سازی لازم است')
        window.license_label.setText('فعال‌سازی لازم است')
        window.license_label.setToolTip('')
        window.license_label.setAccessibleName('فعال‌سازی لازم است')
        while True:
            dialog = ActivationDialog(guard, message, window)
            result = dialog.exec()
            dialog.deleteLater()
            if result != QtWidgets.QDialog.Accepted:
                window._license_exit_requested = True
                if window.thread is None:
                    window.close()
                return
            try:
                payload = guard.check()
            except LicenseError as exc:
                message = str(exc)
                continue
            show_status(payload)
            window.centralWidget().setEnabled(True)
            window._license_check_busy = False
            timer.start()
            return

    def check():
        if window._license_check_busy:
            return
        try:
            guard.check()
        except LicenseError as exc:
            request_activation(str(exc))

    def deactivate():
        if window._license_check_busy:
            return
        if (window.thread is not None or getattr(window, 'map_thread', None) is not None
                or getattr(window, 'detail_thread', None) is not None
                or getattr(getattr(window, 'workflow', None), 'active', False)):
            QtWidgets.QMessageBox.information(window, 'مدیریت لایسنس',
                'برای تغییر لایسنس، ابتدا صبر کنید تا عملیات در حال اجرا پایان یابد.')
            return
        try:
            current = guard.check()
        except LicenseError as exc:
            request_activation(str(exc))
            return
        window._license_check_busy = True
        timer.stop()
        prompt = QtWidgets.QMessageBox(window)
        prompt.setLayoutDirection(QtCore.Qt.RightToLeft)
        prompt.setTextFormat(QtCore.Qt.PlainText)
        prompt.setWindowTitle('غیرفعال‌سازی لایسنس فعلی')
        prompt.setIcon(QtWidgets.QMessageBox.Warning)
        prompt.setText('لایسنس فعلی روی این دستگاه غیرفعال شود؟')
        prompt.setInformativeText(license_summary(current) +
            '\n\nاین تغییر فقط برای حساب فعلی ویندوز روی همین دستگاه است. '
            'برای ادامه باید فایل لایسنس معتبر وارد کنید. اگر وارد نکنید، برنامه بسته می‌شود. '
            'ابتدا کارتان را ذخیره کنید. سابقه و زمان مصرف‌شده حفظ می‌شود.')
        cancel = prompt.addButton('انصراف', QtWidgets.QMessageBox.RejectRole)
        retire = prompt.addButton('غیرفعال‌سازی و ورود لایسنس جدید', QtWidgets.QMessageBox.DestructiveRole)
        prompt.setDefaultButton(cancel)
        prompt.setEscapeButton(cancel)
        prompt.exec()
        approved = prompt.clickedButton() is retire
        prompt.deleteLater()
        if approved:
            try:
                guard.deactivate(current['license_id'], confirmed=True)
            except LicenseError as exc:
                QtWidgets.QMessageBox.warning(window, 'غیرفعال‌سازی انجام نشد', str(exc))
            else:
                request_activation('لایسنس محلی غیرفعال شد. فایل معتبر این دستگاه را انتخاب کنید. '
                                   'ورود دوبارهٔ مجوز قبلی مدت آن را تمدید نمی‌کند.')
                return
        window._license_check_busy = False
        check()
        if not window._license_check_busy:
            timer.start()

    manage = QtWidgets.QPushButton('مدیریت لایسنس  ▾')
    manage.setObjectName('licenseMenu')
    manage.setAccessibleName('مدیریت لایسنس این دستگاه')
    manage.setToolTip('غیرفعال‌سازی لایسنس فعلی و وارد کردن لایسنس جدید')
    menu = QtWidgets.QMenu(manage)
    menu.setLayoutDirection(QtCore.Qt.RightToLeft)
    retire_action = menu.addAction('غیرفعال‌سازی لایسنس فعلی…')
    retire_action.triggered.connect(deactivate)
    manage.setMenu(menu)
    # Remain reachable when the header is hidden in full-screen mode.
    shortcut = QtGui.QShortcut(QtGui.QKeySequence('Ctrl+Shift+L'), window)
    shortcut.activated.connect(deactivate)
    manage.setToolTip(manage.toolTip() + '  (Ctrl+Shift+L)')
    window.license_shortcut = shortcut
    layout = getattr(window, 'header_actions', window.header.layout())
    layout.insertWidget(layout.indexOf(window.license_label) + 1, manage)
    window.license_management = manage
    window.license_deactivate_action = retire_action
    timer.timeout.connect(check)
    timer.start()
    window._license_timer = timer
    window.check_runtime_license = check
