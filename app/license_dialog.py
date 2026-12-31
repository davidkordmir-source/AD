"""Offline activation, local license controls and periodic enforcement."""
from datetime import datetime
from html import escape
import json
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from licensing import LicenseError
from studio_language import direction, english, font_family, initialize, set_language, tr


# Only translate messages at the UI boundary. The verifier owns the original
# exceptions, validations, error codes and stored activation records.
_MESSAGES = {
    'شناسهٔ معتبر دستگاه خوانده نشد.': 'Could not read a valid device ID.',
    'ساختار فایل لایسنس معتبر نیست.': 'The license file format is invalid.',
    'کلید عمومی این نسخه معتبر نیست.': 'The public key of this installation is invalid.',
    'امضای لایسنس معتبر نیست.': 'The license signature is invalid.',
    'امضای لایسنس معتبر نیست؛ فایل دست‌کاری شده یا صادرکننده متفاوت است.':
        'Invalid signature. The file has changed or was signed by another issuer.',
    'این لایسنس متعلق به این نسخه از برنامه نیست.': 'This license does not match this installation.',
    'این لایسنس مخصوص دستگاه دیگری است.': 'This license belongs to another device.',
    'شناسهٔ لایسنس معتبر نیست.': 'The license ID is invalid.',
    'نام دریافت‌کنندهٔ لایسنس معتبر نیست.': 'The license holder’s name is invalid.',
    'مدت لایسنس معتبر نیست.': 'The license duration is invalid.',
    'شناسهٔ کارت شبکه معتبر نیست.': 'The network adapter ID is invalid.',
    'کارت شبکهٔ ثبت‌شده برای این لایسنس شناسایی نشد؛ با صادرکننده تماس بگیرید.':
        'The registered network adapter was not found. Contact the issuer.',
    'تاریخ سیستم قبل از صدور لایسنس است؛ ساعت ویندوز را اصلاح کنید.':
        'The system date predates this license. Correct the Windows clock.',
    'مدت لایسنس تمام شده است؛ برای ادامه فایل جدید از صادرکننده بگیرید.':
        'This license has expired. Request a new file from the issuer to continue.',
    'فایل لایسنس معتبر نیست.': 'The license file is invalid.',
    'اطلاعات فعال‌سازی این حساب ویندوز خوانده نشد؛ فایل لایسنس را دوباره وارد کنید.':
        'Could not read the activation for this Windows account. Import the license again.',
    'ذخیرهٔ فعال‌سازی ممکن نشد؛ دسترسی پوشه یا اجرای هم‌زمان را بررسی کنید.':
        'Could not save the activation. Check folder permissions and close any other instance.',
    'کلید لایسنس داخل برنامه پیدا نشد؛ نسخهٔ کامل را دوباره نصب کنید.':
        'The public verifier is missing. Reinstall the complete application.',
    'اطلاعات محافظت‌شدهٔ فعال‌سازی آسیب دیده است؛ با صادرکننده تماس بگیرید.':
        'The protected activation record is damaged. Contact the issuer.',
    'ساعت ثبت‌شده با زمان پس از راه‌اندازی ویندوز سازگار نیست؛ ساعت را اصلاح کنید یا از صادرکننده لایسنس جدید بگیرید. سوابق فعال‌سازی را حذف نکنید.':
        'The clock conflicts with the protected record. Correct it or request a new license. Keep the activation history.',
    'عقب‌بردن ساعت سیستم شناسایی شد؛ تاریخ و ساعت صحیح را تنظیم کنید.':
        'The system clock has moved back. Set the correct date and time.',
    'سابقهٔ فعال‌سازی این لایسنس پیدا نشد؛ فایل لایسنس را وارد کنید.':
        'The activation record is missing. Import your license file.',
    'شناسهٔ لایسنس با سابقهٔ فعال‌سازی سازگار نیست.':
        'The license ID conflicts with its activation record.',
    'حجم فایل لایسنس معتبر نیست.': 'The license file size is invalid.',
    'فایل انتخاب‌شده لایسنس معتبر نیست.': 'Select a valid license file.',
    'غیرفعال‌سازی به تأیید شما نیاز دارد.': 'Deactivation requires your confirmation.',
    'مجوز فعال تغییر کرده است. مشخصات مجوز فعلی را دوباره بررسی کنید.':
        'The active license has changed. Check its details again.',
    'فایل فعال‌سازی قابل جابه‌جایی نیست. هیچ تغییری انجام نشد.':
        'Could not move the activation file. No changes were made.',
    'نام فایل بایگانی در حال استفاده است. دوباره تلاش کنید.':
        'The archive name is in use. Try again.',
    'برنامه بدون لایسنس فعال اجرا نمی‌شود؛ فایل صادرشده برای همین دستگاه را انتخاب کنید.':
        'A valid license for this device is required to continue.',
    'فایل فعال‌سازی آسیب دیده است.': 'The activation file is damaged.',
    'فعال‌سازی خوانده نشد؛ فایل لایسنس معتبر را دوباره وارد کنید.':
        'Could not read the activation. Import a valid license again.',
    'یک فایل معتبر برای همین دستگاه انتخاب کنید.': 'Choose a valid license for this device.',
    'لایسنس محلی غیرفعال شد. فایل معتبر این دستگاه را انتخاب کنید. ورود دوبارهٔ مجوز قبلی مدت آن را تمدید نمی‌کند.':
        'Local license deactivated. Import a valid license for this device. Importing it again will not extend its term.',
}


def _localized(message):
    return tr(message, _MESSAGES.get(message, 'Check the license for this device or contact the issuer.'))


def license_summary(payload):
    expires = payload.get('display_expires_at', payload['expires_at'])
    try:
        duration = tr('نامحدود', 'Unlimited') if expires is None else (
            tr('تا \u200e', 'Until \u200e') + datetime.fromtimestamp(expires).strftime('%Y-%m-%d %H:%M') + '\u200e')
    except (ValueError, OSError, OverflowError):
        duration = tr('اعتبار زمان‌دار', 'Limited term')
    return payload['customer'] + ' — ' + duration


def _style():
    return 'QWidget { font-family: "' + font_family() + '"; }' + """
    QDialog, QMessageBox, QWidget#activationContent { background:#171C23; color:#F3F6FA; }
    QLabel { background:transparent; color:#F3F6FA; border:0; font-size:14px; }
    QLabel#product { font-weight:600; font-size:16px; color:#B7C6D6; }
    QLabel#title { font-size:22px; font-weight:700; }
    QLabel#details { color:#B7C6D6; }
    QLabel#deviceTitle { font-size:13px; font-weight:600; color:#B7C6D6; }
    QLabel#status { background:#222A34; color:#D9E5EF; border-radius:8px; padding:9px 12px; }
    QLabel#status[notice="success"] { color:#64E0C3; }
    QLabel#status[notice="error"] { color:#FFB4A5; }
    QLineEdit { background:#222A34; border:1px solid #475566; border-radius:7px; padding:9px;
        color:#F3F6FA; selection-background-color:#08796E; selection-color:white; font-size:13px; }
    QPushButton { background:#29333F; color:#F3F6FA; border:1px solid #455464; border-radius:7px;
        font-size:14px; padding:8px 14px; font-weight:600; }
    QPushButton:hover { background:#354353; border-color:#8298AE; }
    QPushButton:pressed { background:#222A34; }
    QPushButton#language, QPushButton#leave { background:transparent; color:#DCE8F1; }
    QPushButton#language:hover, QPushButton#leave:hover { background:#29333F; }
    QPushButton#run { color:white; background:#08796E; border-color:#208D82; }
    QPushButton#run:hover { background:#098377; }
    QPushButton#run:pressed { background:#06665D; }
    QPushButton#deactivate { color:#FFB4A5; }
    QPushButton:focus, QPushButton#run:focus, QLineEdit:focus { border:2px solid #64E0C3; }
    QScrollArea { border:0; background:transparent; }
    QScrollBar:vertical { background:#171C23; width:12px; margin:0; }
    QScrollBar::handle:vertical { background:#688199; border-radius:4px; min-height:24px; margin:0 2px; }
    QScrollBar::handle:vertical:hover { background:#B7C6D6; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
    """


class ActivationDialog(QtWidgets.QDialog):
    def __init__(self, guard, message='', parent=None):
        super().__init__(parent)
        initialize()
        self.guard = guard
        self._notice = (message, None, 'info')
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(14)
        brand = QtWidgets.QHBoxLayout()
        brand.setSpacing(10)
        icon = QtWidgets.QLabel()
        icon.setPixmap(self.windowIcon().pixmap(QtCore.QSize(38, 38), self.devicePixelRatioF()))
        brand.addWidget(icon)
        name = QtWidgets.QLabel('Fast Viewshed Studio Ultra')
        name.setObjectName('product')
        name.setWordWrap(True)
        self._product = name
        brand.addWidget(name, 1)
        self.language_button = QtWidgets.QPushButton()
        self.language_button.setObjectName('language')
        self.language_button.clicked.connect(self._switch_language)
        brand.addWidget(self.language_button)
        layout.addLayout(brand)

        # Keep import and exit reachable when the available logical height is small.
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        body = QtWidgets.QWidget()
        body.setObjectName('activationContent')
        contents = QtWidgets.QVBoxLayout(body)
        contents.setContentsMargins(0, 0, 0, 0)
        contents.setSpacing(10)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName('title')
        self.title.setWordWrap(True)
        contents.addWidget(self.title)
        self.text = QtWidgets.QLabel()
        self.text.setObjectName('details')
        self.text.setWordWrap(True)
        contents.addWidget(self.text)
        self.device_title = QtWidgets.QLabel()
        self.device_title.setObjectName('deviceTitle')
        contents.addWidget(self.device_title)
        self.identity = QtWidgets.QLineEdit(guard.device)
        self.identity.setReadOnly(True)
        self.identity.setCursorPosition(0)
        self.identity.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.identity.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignAbsolute)
        self.device_title.setBuddy(self.identity)
        contents.addWidget(self.identity)
        actions = QtWidgets.QHBoxLayout()
        self.request_button = QtWidgets.QPushButton()
        self.request_button.clicked.connect(self.save_request)
        actions.addWidget(self.request_button)
        self.copy_button = QtWidgets.QPushButton()
        self.copy_button.clicked.connect(self._copy_device)
        actions.addWidget(self.copy_button)
        self._actions = actions
        contents.addLayout(actions)
        self.message = QtWidgets.QLabel()
        self.message.setObjectName('status')
        self.message.setWordWrap(True)
        self.message.setTextFormat(QtCore.Qt.PlainText)
        contents.addWidget(self.message)
        contents.addStretch()
        scroll.setWidget(body)
        self._scroll = scroll
        layout.addWidget(scroll, 1)
        footer = QtWidgets.QHBoxLayout()
        self.import_button = QtWidgets.QPushButton()
        self.import_button.setObjectName('run')
        self.import_button.clicked.connect(self.choose_license)
        self.import_button.setMinimumHeight(44)
        footer.addWidget(self.import_button, 1)
        self.close_button = QtWidgets.QPushButton()
        self.close_button.setObjectName('leave')
        self.close_button.setMinimumHeight(44)
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        for button in (self.language_button, self.request_button, self.copy_button, self.close_button):
            button.setAutoDefault(False)
        self.import_button.setDefault(True)
        self.import_button.setFocus()
        self._translate()
        area = self.screen().availableGeometry()
        self.resize(min(636, area.width() - 30), min(450, area.height() - 70))

    def _fit_actions(self):
        # Keep both commands readable at high DPI, even with a vertical scrollbar.
        available = self.contentsRect().width() - 48 - 12
        needed = self.request_button.sizeHint().width() + self.copy_button.sizeHint().width() + self._actions.spacing()
        layout = (QtWidgets.QBoxLayout.TopToBottom if available < needed
                  else QtWidgets.QBoxLayout.LeftToRight)
        if layout != self._actions.direction():
            self._actions.setDirection(layout)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_actions()

    def _translate(self):
        self.setLayoutDirection(direction())
        self.setStyleSheet(_style())
        alignment = QtCore.Qt.AlignLeft if english() else QtCore.Qt.AlignRight
        self._product.setAlignment(alignment | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter)
        self.setWindowTitle(tr('فعال‌سازی', 'Activation') + '  •  Fast Viewshed Studio Ultra')
        self.language_button.setText(tr('English', 'فارسی'))
        self.language_button.setAccessibleName(tr('تغییر زبان به انگلیسی', 'Switch to Persian'))
        self.title.setText(tr('فعال‌سازی آفلاین این دستگاه', 'Activate this device offline'))
        self.text.setText(tr(
            'اگر مجوز دارید، فایل آن را وارد کنید. برای دریافت مجوز، درخواست این دستگاه را ذخیره کنید و خصوصی برای صادرکننده بفرستید. ورود دوبارهٔ همان فایل، مدت اعتبار را تمدید نمی‌کند.',
            'Import your license file below. If you need a license, save a request for this device and send it privately to the issuer. Importing the same file again does not extend its term.'))
        label = tr('شناسهٔ این دستگاه', 'Device ID')
        self.device_title.setText(label)
        self.identity.setAccessibleName(label)
        self.message.setAccessibleName(tr('وضعیت فعال‌سازی', 'Activation status'))
        self.request_button.setText(tr('ذخیرهٔ درخواست فعال‌سازی…', 'Save activation request…'))
        self.copy_button.setText(tr('کپی شناسهٔ دستگاه', 'Copy device ID'))
        action = tr('وارد کردن فایل لایسنس جدید', 'Import a license file')
        self.import_button.setText(action + '…')
        self.import_button.setAccessibleName(action)
        self.close_button.setText(tr('خروج', 'Exit'))
        self._fit_actions()
        self._show_notice()

    def _switch_language(self):
        if set_language('fa' if english() else 'en'):
            self._translate()
            owner = self.parentWidget()
            if owner is not None and hasattr(owner, 'refresh_license_language'):
                owner.refresh_license_language()
        else:
            self._notify('زبان ذخیره نشد. دسترسی به پوشهٔ تنظیمات را بررسی کنید.',
                         'Could not save the language. Check your settings folder permissions.', 'error')

    def _copy_device(self):
        QtWidgets.QApplication.clipboard().setText(self.guard.device)
        self._notify('شناسهٔ دستگاه کپی شد.', 'Device ID copied.', 'success')

    def _notify(self, fa, en=None, kind='info'):
        self._notice = (fa, en, kind)
        self._show_notice()
        QtCore.QTimer.singleShot(0, self, lambda: self._scroll.ensureWidgetVisible(self.message))

    def _show_notice(self):
        fa, en, kind = self._notice
        self.message.setText((tr(fa, en) if en else _localized(fa)) if fa else '')
        self.message.setVisible(bool(fa))
        self.message.setProperty('notice', kind)
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)

    def save_request(self):
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, tr('ذخیرهٔ درخواست', 'Save activation request'), 'FastViewshed.fvrequest',
            tr('درخواست فعال‌سازی (*.fvrequest)', 'Activation request (*.fvrequest)'))
        if filename:
            self.export_request(filename)

    def export_request(self, filename):
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix('.fvrequest')
            if path.exists():
                self._notify('نام این درخواست قبلاً استفاده شده است. نام دیگری انتخاب کنید.',
                             'This request already exists. Choose another name.', 'error')
                return False
        if path.suffix.casefold() != '.fvrequest' or path.is_symlink():
            self._notify('نام فایل درخواست باید به .fvrequest ختم شود.',
                         'Use the .fvrequest extension for the activation request.', 'error')
            return False
        stream = QtCore.QSaveFile(str(path))
        stream.setDirectWriteFallback(False)
        try:
            payload = json.dumps(self.guard.request(), indent=2).encode('utf-8')
            if not stream.open(QtCore.QIODevice.WriteOnly) or stream.write(payload) != len(payload) or not stream.commit():
                raise OSError()
        except (OSError, LicenseError):
            stream.cancelWriting()
            self._notify('درخواست ذخیره نشد. یک پوشهٔ محلی با دسترسی نوشتن انتخاب کنید.',
                         'Could not save the request. Choose a writable local folder.', 'error')
            return False
        self._notify('درخواست ذخیره شد. آن را به‌صورت خصوصی برای صادرکننده بفرستید.',
                     'Request saved. Send it privately to the issuer.', 'success')
        return True

    def choose_license(self):
        filename, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, tr('فایل لایسنس', 'Import a license'), '',
            tr('مجوز برنامه (*.fvlicense)', 'Fast Viewshed license (*.fvlicense)'))
        if filename:
            self.import_license(filename)

    def import_license(self, filename):
        if Path(filename).suffix.casefold() != '.fvlicense':
            self._notify('فایل مجوز با پسوند .fvlicense را انتخاب کنید. درخواست دستگاه، مجوز نیست.',
                         'Choose the .fvlicense file returned by the issuer. A device request cannot activate the app.', 'error')
            return False
        try:
            payload = self.guard.activate(filename)
            self.message.setText(tr('فعال شد — ', 'Activated — ') + license_summary(payload))
            self.accept()
            return True
        except (OSError, LicenseError, RecursionError, UnicodeError) as exc:
            if isinstance(exc, LicenseError):
                self._notify(str(exc), kind='error')
            else:
                self._notify('خواندن فایل مجوز ممکن نیست. فایل و دسترسی پوشه را بررسی کنید.',
                             'Could not read the license. Check the file and folder permissions.', 'error')
            return False


def enforce_runtime_license(window, guard):
    window.license_guard = guard
    window._license_exit_requested = False
    window._license_check_busy = False
    window.license_label.setTextFormat(QtCore.Qt.PlainText)
    window.license_label.setAlignment(QtCore.Qt.AlignCenter)
    window.license_label.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)

    class ResponsiveStatus(QtCore.QObject):
        measuring = False

        @staticmethod
        def row_width(row, badge):
            items = [row.itemAt(i) for i in range(row.count())]
            items = [item for item in items if item.widget() is not badge]
            return sum(max(item.minimumSize().width(), item.sizeHint().width())
                       for item in items) + row.spacing() * max(0, len(items) - 1)

        def update(self):
            if self.measuring or not getattr(window, '_license_caption', ''):
                return
            self.measuring = True
            try:
                self.place()
            finally:
                self.measuring = False

        def place(self):
            header = window.header
            badge = window.license_label
            wide = window._license_caption
            layout = header.layout()
            actions = getattr(window, 'header_actions', layout)
            if not hasattr(window, 'header_brand'):
                available = header.width() - self.row_width(actions, badge) - 24
                text = wide if available >= badge.fontMetrics().horizontalAdvance(wide) + 22 else tr('●  فعال', '●  Active')
                minimum = badge.fontMetrics().horizontalAdvance(text) + 14
                badge.setText(text)
                badge.setMinimumWidth(minimum)
                badge.setVisible(available >= minimum + 4)
                return

            # Windows may constrain a requested size to the monitor between
            # two layout passes. Reserve the polished widths before Qt can
            # squeeze a native menu button or the text next to it.
            brand = window.header_brand
            for button in header.findChildren(QtWidgets.QAbstractButton, options=QtCore.Qt.FindDirectChildrenOnly):
                button.ensurePolished()
                natural = max(button.sizeHint().width() + 4,
                              button.fontMetrics().horizontalAdvance(button.text()) + 24)
                if button.minimumWidth() != natural:
                    button.setMinimumWidth(natural)
            if badge.text() != wide:
                badge.setText(wide)
            minimum = max(badge.sizeHint().width(), badge.fontMetrics().horizontalAdvance(wide) + 20)
            if badge.minimumWidth() != minimum:
                badge.setMinimumWidth(minimum)
            badge.show()
            margins = layout.contentsMargins()
            limit = max(window.minimumWidth(), window.screen().availableGeometry().width())
            space = min(header.width(), limit) - margins.left() - margins.right()
            title = self.row_width(brand, badge)
            controls = self.row_width(actions, badge)
            stacked = space < max(1100, title + controls + minimum + 48)
            direction = QtWidgets.QBoxLayout.TopToBottom if stacked else QtWidgets.QBoxLayout.LeftToRight
            changed = layout.direction() != direction
            if changed:
                layout.setDirection(direction)
            # At compact widths share the shorter title row. On a very
            # small display reserve a row of its own for the complete date.
            target = layout if stacked and space < title + minimum + 16 else brand
            if target.indexOf(badge) < 0:
                for row in (actions, brand, layout):
                    if row.indexOf(badge) >= 0:
                        row.removeWidget(badge)
                        break
                target.addWidget(badge)
                changed = True
            if changed:
                layout.invalidate()
                header.updateGeometry()

        def eventFilter(self, sender, event):
            if event.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show, QtCore.QEvent.FontChange,
                               QtCore.QEvent.LayoutDirectionChange, QtCore.QEvent.LayoutRequest):
                self.update()
            return False
    window._license_caption = ''
    window._license_style = ResponsiveStatus(window)
    window.header.installEventFilter(window._license_style)

    presentation = {}

    def show_status(payload):
        # Retain only the two fields already shown in the badge and tooltip.
        presentation.update(customer=payload['customer'], expires_at=payload.get('display_expires_at', payload['expires_at']))
        status = license_summary(presentation)
        window.license_label.setToolTip('<span>' + escape(status) + '</span>')
        window.license_label.setAccessibleName(status)
        window._license_caption = '●  ' + status.rsplit(' — ', 1)[-1]
        window.license_management.setToolTip(tr('تغییر مجوز این دستگاه', 'Change this device’s license') +
                                               '  (Ctrl+Shift+L)\n' + status.rsplit(' — ', 1)[-1])
        window._license_style.update()
    window.show_license_status = show_status
    timer = QtCore.QTimer(window)
    timer.setInterval(15000)

    def show_locked():
        pending = tr('فعال‌سازی لازم است', 'Activation required')
        window.license_management.setToolTip(pending)
        window.license_label.setText(pending)
        window.license_label.setToolTip('')
        window.license_label.setAccessibleName(pending)

    def request_activation(message):
        window._license_check_busy = True
        timer.stop()
        window.cancel_event.set()
        window.centralWidget().setEnabled(False)
        window._license_caption = ''
        presentation.clear()
        show_locked()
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

    def info(icon, title, text):
        notice = QtWidgets.QMessageBox(window)
        notice.setProperty('studioLicensePrompt', True)
        notice.setLayoutDirection(direction())
        notice.setStyleSheet(_style())
        notice.setWindowTitle(title)
        notice.setIcon(icon)
        notice.setTextFormat(QtCore.Qt.PlainText)
        notice.setText(text)
        notice.addButton(tr('بستن', 'Close'), QtWidgets.QMessageBox.AcceptRole)
        notice.exec()
        notice.deleteLater()

    def deactivate():
        if window._license_check_busy:
            return
        if (window.thread is not None or getattr(window, 'map_thread', None) is not None
                or getattr(window, 'detail_thread', None) is not None
                or getattr(getattr(window, 'workflow', None), 'active', False)):
            info(QtWidgets.QMessageBox.Information, tr('مدیریت لایسنس', 'Manage license'),
                 tr('برای تغییر لایسنس، ابتدا صبر کنید تا عملیات در حال اجرا پایان یابد.',
                    'Wait until the current task finishes before changing the license.'))
            return
        try:
            current = guard.check()
        except LicenseError as exc:
            request_activation(str(exc))
            return
        window._license_check_busy = True
        timer.stop()
        prompt = QtWidgets.QMessageBox(window)
        prompt.setProperty('studioLicensePrompt', True)
        prompt.setLayoutDirection(direction())
        prompt.setStyleSheet(_style())
        prompt.setTextFormat(QtCore.Qt.PlainText)
        prompt.setWindowTitle(tr('غیرفعال‌سازی لایسنس فعلی', 'Deactivate current license'))
        prompt.setIcon(QtWidgets.QMessageBox.Warning)
        prompt.setText(tr('لایسنس فعلی روی این دستگاه غیرفعال شود؟', 'Deactivate the license on this device?'))
        prompt.setInformativeText(license_summary(current) + '\n\n' + tr(
            'ابتدا کارتان را ذخیره کنید. این تغییر فقط برای حساب فعلی ویندوز روی همین دستگاه است. '
            'برای ادامه باید مجوز معتبر وارد کنید. در غیر این صورت برنامه بسته می‌شود. سابقه و زمان مصرف‌شده حفظ می‌شود.',
            'Save your work first. Only this Windows account on this device is affected. '
            'Import a valid license to continue or the app will close. Activation history and elapsed time are preserved.'))
        cancel = prompt.addButton(tr('انصراف', 'Cancel'), QtWidgets.QMessageBox.RejectRole)
        retire = prompt.addButton(tr('غیرفعال‌سازی و ورود لایسنس جدید', 'Deactivate and import a license'),
                                  QtWidgets.QMessageBox.DestructiveRole)
        retire.setObjectName('deactivate')
        prompt.setDefaultButton(cancel)
        prompt.setEscapeButton(cancel)
        prompt.exec()
        approved = prompt.clickedButton() is retire
        prompt.deleteLater()
        if approved:
            try:
                guard.deactivate(current['license_id'], confirmed=True)
            except LicenseError as exc:
                info(QtWidgets.QMessageBox.Warning, tr('غیرفعال‌سازی انجام نشد', 'Deactivation failed'), _localized(str(exc)))
            else:
                request_activation('لایسنس محلی غیرفعال شد. فایل معتبر این دستگاه را انتخاب کنید. '
                                   'ورود دوبارهٔ مجوز قبلی مدت آن را تمدید نمی‌کند.')
                return
        window._license_check_busy = False
        check()
        if not window._license_check_busy:
            timer.start()

    manage = QtWidgets.QPushButton()
    manage.setObjectName('licenseMenu')
    menu = QtWidgets.QMenu(manage)
    retire_action = menu.addAction('')
    retire_action.triggered.connect(deactivate)
    manage.setMenu(menu)
    # Remain reachable when the header is hidden in full-screen mode.
    shortcut = QtGui.QShortcut(QtGui.QKeySequence('Ctrl+Shift+L'), window)
    shortcut.activated.connect(deactivate)
    window.license_shortcut = shortcut
    layout = getattr(window, 'header_actions', window.header.layout())
    layout.insertWidget(layout.indexOf(window.license_label) + 1, manage)
    window.license_management = manage
    window.license_deactivate_action = retire_action
    def refresh_language():
        menu.setLayoutDirection(direction())
        manage.setText(tr('مدیریت لایسنس  ▾', 'Manage license  ▾'))
        manage.setAccessibleName(tr('مدیریت لایسنس این دستگاه', 'Manage this device’s license'))
        manage.setToolTip(tr('غیرفعال‌سازی لایسنس فعلی و وارد کردن لایسنس جدید',
                             'Deactivate the current license and import another') + '  (Ctrl+Shift+L)')
        retire_action.setText(tr('غیرفعال‌سازی لایسنس فعلی…', 'Deactivate current license…'))
        if presentation:
            show_status(presentation)
        elif window._license_check_busy:
            show_locked()

    window.refresh_license_language = refresh_language
    refresh_language()
    timer.timeout.connect(check)
    timer.start()
    window._license_timer = timer
    window.check_runtime_license = check
