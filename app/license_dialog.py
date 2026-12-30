"""Activation UI and periodic enforcement for the licensed Windows application."""
from datetime import datetime
import json
from pathlib import Path
from PySide6 import QtCore, QtWidgets
from licensing import LicenseError
from professional_ui import STYLE


def license_summary(payload):
    expires = payload.get('display_expires_at', payload['expires_at'])
    duration = 'نامحدود' if expires is None else 'تا ' + datetime.fromtimestamp(expires).strftime('%Y-%m-%d %H:%M')
    return payload['customer'] + ' — ' + duration


class ActivationDialog(QtWidgets.QDialog):
    def __init__(self, guard, message='', parent=None):
        super().__init__(parent)
        self.guard = guard
        self.setWindowTitle('فعال‌سازی Fast Viewshed')
        self.setLayoutDirection(QtCore.Qt.RightToLeft)
        self.setStyleSheet(STYLE)
        self.resize(620, 360)
        layout = QtWidgets.QVBoxLayout(self)
        title = QtWidgets.QLabel('فعال‌سازی برای این دستگاه')
        title.setObjectName('title')
        layout.addWidget(title)
        text = QtWidgets.QLabel('فایل درخواست را برای صادرکننده بفرستید و فایل لایسنس دریافتی را وارد کنید.\nمدت لایسنس جدید از اولین فعال‌سازی روی همین دستگاه شروع می‌شود؛ ورود دوباره آن را تمدید نمی‌کند.')
        text.setWordWrap(True)
        layout.addWidget(text)
        identity = QtWidgets.QLineEdit(guard.device)
        identity.setReadOnly(True)
        identity.setLayoutDirection(QtCore.Qt.LeftToRight)
        layout.addWidget(identity)
        self.message = QtWidgets.QLabel(message)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        save = QtWidgets.QPushButton('ذخیرهٔ درخواست فعال‌سازی…')
        save.clicked.connect(self.save_request)
        layout.addWidget(save)
        copy = QtWidgets.QPushButton('کپی شناسهٔ دستگاه')
        copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(guard.device))
        layout.addWidget(copy)
        activate = QtWidgets.QPushButton('وارد کردن فایل لایسنس جدید…')
        activate.setAccessibleName('وارد کردن فایل لایسنس جدید')
        self.import_button = activate
        activate.setObjectName('run')
        activate.clicked.connect(self.choose_license)
        layout.addWidget(activate)
        close = QtWidgets.QPushButton('خروج')
        close.clicked.connect(self.reject)
        layout.addWidget(close)

    def save_request(self):
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'ذخیرهٔ درخواست', 'FastViewshed.fvrequest', 'Activation request (*.fvrequest)')
        if filename:
            try:
                Path(filename).write_text(json.dumps(self.guard.request(), indent=2), encoding='utf-8')
                self.message.setText('درخواست ذخیره شد؛ همین فایل را برای صادرکننده بفرستید.')
            except OSError as exc:
                self.message.setText(str(exc))

    def choose_license(self):
        filename, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'فایل لایسنس', '', 'Fast Viewshed license (*.fvlicense)')
        if filename:
            self.import_license(filename)

    def import_license(self, filename):
        try:
            payload = self.guard.activate(filename)
            self.message.setText('فعال شد: ' + license_summary(payload))
            self.accept()
            return True
        except (OSError, LicenseError) as exc:
            self.message.setText(str(exc))
            return False


def enforce_runtime_license(window, guard):
    window.license_guard = guard
    window._license_exit_requested = False
    window._license_check_busy = False
    timer = QtCore.QTimer(window)
    timer.setInterval(15000)

    def request_activation(message):
        window._license_check_busy = True
        timer.stop()
        window.cancel_event.set()
        window.centralWidget().setEnabled(False)
        window.license_label.setText('فعال‌سازی لازم است')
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
            window.license_label.setText('لایسنس فعال: ' + license_summary(payload))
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

    manage = QtWidgets.QPushButton('مدیریت لایسنس')
    manage.setAccessibleName('مدیریت لایسنس این دستگاه')
    manage.setToolTip('غیرفعال‌سازی لایسنس فعلی و وارد کردن لایسنس جدید')
    menu = QtWidgets.QMenu(manage)
    menu.setLayoutDirection(QtCore.Qt.RightToLeft)
    retire_action = menu.addAction('غیرفعال‌سازی لایسنس فعلی…')
    retire_action.triggered.connect(deactivate)
    manage.setMenu(menu)
    layout = window.header.layout()
    layout.insertWidget(layout.indexOf(window.license_label) + 1, manage)
    window.license_management = manage
    window.license_deactivate_action = retire_action
    timer.timeout.connect(check)
    timer.start()
    window._license_timer = timer
    window.check_runtime_license = check
