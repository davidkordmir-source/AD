"""Offline batch processing and manually saved desktop actions."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from PySide6 import QtCore, QtWidgets


def attribute_row(feature):
    return {key: feature.GetFieldAsString(i) if feature.IsFieldSetAndNotNull(i) else None
            for i, key in enumerate(feature.keys())}


def legacy_workflow_settings(path, sections):
    """Read only retained preferences and macros, never legacy analysis runs."""
    result = {section: {} for section in sections}
    if not sections or not path.is_file():
        return result
    uri = path.resolve().as_uri() + '?mode=ro&immutable=1'
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workflow_settings'").fetchone():
                return result
            for section in sections:
                for name, value in db.execute(
                        'SELECT name, value FROM workflow_settings WHERE section=? ORDER BY rowid', (section,)):
                    try:
                        decoded = json.loads(value)
                    except (TypeError, ValueError):
                        continue
                    if section != 'actions' or valid_action(decoded):
                        result[section][name] = decoded
    except (OSError, sqlite3.Error):
        # A stale/damaged retired database must not disable live analysis.
        pass
    return result


def valid_action(value):
    return (isinstance(value, dict) and isinstance(value.get('initial'), dict)
            and isinstance(value.get('steps'), list))


def save_actions(path, actions):
    """Commit a complete actions file atomically, on explicit macro save only."""
    data = (json.dumps(actions, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    path.parent.mkdir(parents=True, exist_ok=True)
    file = QtCore.QSaveFile(str(path))
    if not file.open(QtCore.QIODevice.WriteOnly):
        raise OSError(file.errorString())
    if file.write(data) != len(data):
        file.cancelWriting()
        raise OSError(file.errorString())
    if not file.commit():
        raise OSError(file.errorString())


class DesktopWorkflow(QtWidgets.QWidget):
    """Replay semantic commands on each input, waiting for each worker to finish."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.active = False
        self.replaying = False
        self.waiting_for_map = False
        self.recording = None
        self.muted = False
        self.saved_run = False
        prefs = window.preferences
        self.actions_path = prefs.folder / 'saved_actions.json'
        sections = []
        if not self.actions_path.is_file():
            sections.append('actions')
        if not isinstance(prefs.data.get('workflow_columns'), dict):
            sections.append('columns')
        old = legacy_workflow_settings(prefs.folder / 'analysis_history.sqlite', sections)
        self.mapping = dict(old.get('columns') if 'columns' in old else prefs.data['workflow_columns'])
        self.actions = old.get('actions', {})
        self.actions_load_error = False
        if self.actions_path.is_file():
            try:
                actions = json.loads(self.actions_path.read_text(encoding='utf-8'))
                if not isinstance(actions, dict):
                    raise ValueError('فایل اکشن‌های ذخیره‌شده معتبر نیست.')
                self.actions = {name: action for name, action in actions.items() if valid_action(action)}
            except (OSError, ValueError) as exc:
                window.log.appendPlainText(f'خواندن اکشن‌های ذخیره‌شده ممکن نشد. {exc}')
                self.actions_load_error = True
        # Apply units before numeric values, since unit changes adjust the spin-box limits.
        self.controls = {**window.unit_boxes, **{k: v for k, v in window.inputs.items() if k != 'points'},
                         **{k + '_from_field': v for k, v in window.height_modes.items()},
                         'resolution_factor': window.resolution, 'auto_coarsen': window.auto_coarsen,
                         'curvature_enabled': window.curvature, 'separate_outputs': window.separate,
                         'merge_coverage': window.merge, 'preview_mode': window.preview_mode,
                         'map_view': window.view_selector, 'country_labels': window.country_labels_toggle}
        for key, widget in self.controls.items():
            if isinstance(widget, QtWidgets.QComboBox):
                signal = widget.currentIndexChanged
            elif isinstance(widget, QtWidgets.QCheckBox):
                signal = widget.toggled
            elif isinstance(widget, QtWidgets.QLineEdit):
                signal = widget.editingFinished
            else:
                signal = widget.valueChanged
            signal.connect(lambda *_, name=key: self.changed(name))
        layout = QtWidgets.QVBoxLayout(self)
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText('نام اکشن جدید')
        layout.addWidget(self.name)
        buttons = QtWidgets.QHBoxLayout()
        layout.addLayout(buttons)
        self.record_button = QtWidgets.QPushButton('●  ضبط')
        self.stop_button = QtWidgets.QPushButton('■  توقف و ذخیره')
        self.record_button.clicked.connect(self.start_recording)
        self.stop_button.clicked.connect(self.stop_recording)
        buttons.addWidget(self.record_button)
        buttons.addWidget(self.stop_button)
        self.record_status = QtWidgets.QLabel('')
        layout.addWidget(self.record_status)
        self.action_list = QtWidgets.QComboBox()
        self.action_list.addItems(self.actions)
        layout.addWidget(self.action_list)
        self.play_button = QtWidgets.QPushButton('▶  اجرای اکشن و ذخیره برای فایل‌های انتخابی')
        self.play_button.clicked.connect(self.play)
        layout.addWidget(self.play_button)
        hint = QtWidgets.QLabel('هنگام ضبط، تنظیمات و هر بار محاسبه به ترتیب ذخیره می‌شوند. اگر محاسبه‌ای ضبط نکنید، اکشن در پایان هر فایل یک بار محاسبه می‌کند.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        window.map_view.zoomed.connect(lambda factor: self.record('zoom', value=factor))
        window.map_view.panned.connect(lambda x, y: self.record('pan', x=x, y=y))
        window.preview_selector.activated.connect(
            lambda _: self.record('preview', value=window.preview_selector.currentData()))
        self.update_buttons()

    @contextmanager
    def quiet(self):
        previous = self.muted
        self.muted = True
        try:
            yield
        finally:
            self.muted = previous

    def read(self, key):
        widget = self.controls[key]
        if isinstance(widget, QtWidgets.QComboBox):
            if key == 'combined_name_value':
                return {'text': widget.currentText(), 'index': widget.currentIndex()}
            data = widget.currentData()
            return widget.currentText() if data is None else data
        if isinstance(widget, QtWidgets.QCheckBox):
            return widget.isChecked()
        if isinstance(widget, QtWidgets.QLineEdit):
            return widget.text().strip()
        return widget.value()

    def write(self, key, value):
        widget = self.controls[key]
        if isinstance(widget, QtWidgets.QComboBox):
            if key == 'combined_name_value':
                # Rebind output naming to this input's distinct values.
                index = widget.findText(value['text'])
                if index < 0 and widget.count():
                    index = value['index'] if 0 <= value['index'] < widget.count() else 0
            else:
                index = widget.findData(value)
                if index < 0 and isinstance(value, str):
                    index = widget.findText(value, QtCore.Qt.MatchExactly | QtCore.Qt.MatchCaseSensitive)
                if index < 0 and key.endswith('_field') and value:
                    matches = [i for i in range(widget.count())
                               if widget.itemText(i).casefold() == value.casefold()]
                    if len(matches) == 1:
                        index = matches[0]
                    else:
                        widget.addItem(f'{value} (ستون پیدا نشد)', value)
                        index = widget.count() - 1
            widget.setCurrentIndex(index)
        elif isinstance(widget, QtWidgets.QCheckBox):
            widget.setChecked(value)
        elif isinstance(widget, QtWidgets.QLineEdit):
            widget.setText(value)
        else:
            widget.setValue(value)

    def changed(self, key):
        if self.muted or self.replaying:
            return
        value = self.read(key)
        if key.endswith(('_field', '_from_field', '_unit')) or key in ('sector_mode', 'combined_name_value'):
            self.mapping[key] = value
            self.window.preferences.data['workflow_columns'] = dict(self.mapping)
            try:
                self.window.preferences.save()
            except OSError as exc:
                self.window.show_error(f'ذخیرهٔ تنظیمات کاربر ممکن نشد. {exc}')
        self.record('set', key=key, value=value)
        # A unit change may restore both spin boxes without emitting their signals.
        if self.recording is not None and (key == 'spacing_mode' or
                (key == 'output_epsg' and self.read('spacing_mode') == 'projection')):
            for axis in ('spacing_x', 'spacing_y'):
                self.record('set', key=axis, value=self.read(axis))

    def restore_mapping(self):
        with self.quiet():
            for key in self.controls:
                if key in self.mapping:
                    self.write(key, self.mapping[key])

    def snapshot(self):
        return {key: self.read(key) for key in self.controls
                if key not in ('dem', 'output_dir') or self.read(key)}

    def update_buttons(self):
        self.record_button.setEnabled(not self.active and self.recording is None)
        self.stop_button.setEnabled(self.recording is not None)
        self.play_button.setEnabled(bool(self.actions) and not self.active and self.recording is None)
        self.record_status.setText(f'در حال ضبط · {len(self.recording["steps"])} گام'
                                   if self.recording is not None else '')
        tab = self.window.tabs.indexOf(self)
        if tab >= 0:
            self.window.tabs.setTabText(tab, '● در حال ضبط' if self.recording is not None else 'اکشن‌ها')

    def start_recording(self):
        if self.active or self.recording is not None:
            return
        self.recording = {'initial': self.snapshot(), 'steps': []}
        self.update_buttons()

    def record(self, op, **arguments):
        if self.recording is not None and not self.muted and not self.replaying:
            self.recording['steps'].append({'op': op, **arguments})
            self.update_buttons()

    def stop_recording(self):
        if self.recording is None:
            return
        base = self.name.text().strip() or 'اکشن'
        name = base
        suffix = 2
        if self.actions_load_error:
            self.window.show_error('برای محافظت از داده‌ها، فایل خوانده‌نشدهٔ اکشن‌ها بازنویسی نشد.')
            return
        while name in self.actions:
            name = f'{base} {suffix}'
            suffix += 1
        try:
            save_actions(self.actions_path, {**self.actions, name: self.recording})
        except (OSError, ValueError, TypeError) as exc:
            self.window.show_error(f'ذخیرهٔ اکشن ممکن نشد. {exc}')
            return
        self.actions[name] = self.recording
        self.recording = None
        self.action_list.addItem(name)
        self.action_list.setCurrentText(name)
        self.name.clear()
        self.update_buttons()

    def play(self):
        name = self.action_list.currentText()
        if self.recording is None and name in self.actions:
            self.begin(self.actions[name])

    def begin(self, action=None):
        if self.active:
            return
        w = self.window
        paths = w.selected_paths()
        if not paths or (len(paths) == 1 and paths[0] != w.loaded_shape):
            w.show_error('ابتدا ستون‌های شیپ‌فایل فعلی را بخوانید.')
            return
        self.replaying = action is not None
        if action is None:
            initial = self.snapshot()
            self.record('run', controls=initial)
            action = {'initial': initial, 'steps': []}
        self.initial = action['initial']
        if 'spacing_mode' not in self.initial:
            self.initial = {**self.initial, 'spacing_mode': 'square'}
        self.steps = list(action['steps'])
        if not any(step['op'] == 'run' for step in self.steps):
            self.steps.append({'op': 'run'})
        self.paths = paths
        w.studio_queue.set_paths(paths)
        w.studio_summary.set_counts(len(paths), 0)
        self.index = -1
        self.step_index = 0
        self.failed_files = 0
        self.outputs_saved = 0
        self.points_saved = 0
        self.points_skipped = 0
        self.active = True
        self.next_file = True
        self.saved_run = False
        w.cancel_event.clear()
        w.form_widget.setEnabled(False)
        w.run_button.setEnabled(False)
        w.cancel_button.setEnabled(True)
        self.update_buttons()
        self.advance()

    def advance(self):
        if not self.active:
            return
        w = self.window
        if w.cancel_event.is_set():
            self.finish(cancelled=True)
            return
        try:
            with self.quiet():
                if self.next_file:
                    if 0 <= self.index < len(self.paths) and not self.file_failed:
                        w.studio_queue.mark(self.paths[self.index], 'done')
                    self.index += 1
                    if self.index == len(self.paths):
                        self.finish()
                        return
                    self.next_file = False
                    self.step_index = 0
                    self.pending_logs = []
                    path = self.paths[self.index]
                    self.file_failed = False
                    w.studio_queue.mark(path, 'running')
                    w.result_folder = None
                    w.open_button.setEnabled(False)
                    w.log.appendPlainText(f'\nفایل {self.index + 1} از {len(self.paths)} · {path}')
                    w.select_current_path(path)
                    if w.loaded_shape != path:
                        w.load_fields(raise_errors=True)
                    for key, value in self.initial.items():
                        self.write(key, value)
                while self.step_index < len(self.steps):
                    step = self.steps[self.step_index]
                    if step['op'] in ('background', 'default_background') and w.map_thread is not None:
                        self.waiting_for_map = True
                        return
                    self.step_index += 1
                    if step['op'] == 'run':
                        for key, value in step.get('controls', {}).items():
                            self.write(key, value)
                        self.saved_run = False
                        w.launch_analysis()
                        return  # The worker signals completion after the files have been flushed.
                    self.apply_step(step)
                    if self.waiting_for_map:
                        return
                self.next_file = True
        except Exception as exc:
            self.file_error(str(exc))
        QtCore.QTimer.singleShot(0, self.advance)

    def apply_step(self, step):
        w = self.window
        op = step['op']
        if op == 'set':
            self.write(step['key'], step['value'])
        elif op == 'zoom':
            w.map_view.zoom_by(step['value'])
        elif op == 'pan':
            w.map_view.pan_relative(step['x'], step['y'])
        elif op == 'world':
            w.map_view.fit_world()
        elif op == 'points':
            w.fit_input_points()
        elif op == 'preview':
            index = w.preview_selector.findData(step['value'])
            if index >= 0:
                w.preview_selector.setCurrentIndex(index)
        elif op == 'history_color':
            pass  # A retired history-only step in older saved macros.
        elif op == 'background':
            record = step['map']
            if w.preferences.data.get('map') != record:
                self.waiting_for_map = True
                kwargs = {'relief': True} if record.get('relief') else {}
                w.start_map_load(record['path'], record.get('layer'), record.get('source_epsg'), persist=False, **kwargs)
        elif op == 'default_background':
            if w.preferences.data.get('map'):
                w.restore_background_map()
        elif op == 'read_fields':
            w.load_fields(raise_errors=True)
            for key, value in step['controls'].items():
                self.write(key, value)
        elif op == 'save_log':
            self.pending_logs.append((Path(step['name']).name, w.log.toPlainText()))
            if w.result_folder:
                self.flush_logs(w.result_folder)
        elif op == 'open_result':
            w.open_results()
        else:
            raise ValueError(f'گام ناشناخته در اکشن: {op}')

    def file_error(self, message):
        self.failed_files += 1
        self.next_file = True
        self.file_failed = True
        self.window.studio_queue.mark(self.paths[self.index], 'error')
        self.window.show_error(f'{self.paths[self.index]}\n{message}')

    def flush_logs(self, folder):
        if self.pending_logs:
            target = Path(folder) / 'logs'
            target.mkdir(exist_ok=True)
            for name, text in self.pending_logs:
                (target / name).write_text(text, encoding='utf-8')
            self.pending_logs.clear()

    def output_saved(self, folder, report):
        self.saved_run = True
        self.outputs_saved += 1
        self.window.studio_summary.set_counts(len(self.paths), self.outputs_saved)
        self.points_saved += report['succeeded_records']
        self.points_skipped += report['skipped_count']
        self.flush_logs(folder)

    def map_finished(self, error):
        if self.active and self.waiting_for_map:
            self.waiting_for_map = False
            if error:
                self.file_error(error)
            self.advance()

    def worker_finished(self):
        if not self.active:
            return
        if not self.saved_run and not self.window.cancel_event.is_set():
            self.failed_files += 1
            self.next_file = True
            self.file_failed = True
            self.window.studio_queue.mark(self.paths[self.index], 'error')
        self.advance()

    def finish(self, cancelled=False):
        w = self.window
        self.active = False
        self.replaying = False
        self.waiting_for_map = False
        w.form_widget.setEnabled(True)
        w.run_button.setEnabled(True)
        w.cancel_button.setEnabled(False)
        self.update_buttons()
        if w._close_after_analysis:
            QtCore.QTimer.singleShot(0, w.close)
        if cancelled:
            for path in self.paths[max(self.index, 0):]:
                w.studio_queue.mark(path, 'cancelled')
            message = f'صف لغو شد · {self.outputs_saved} نتیجه ذخیره شد.'
        elif len(self.paths) > 1:
            message = (f'پایان صف · {len(self.paths)} فایل، {self.outputs_saved} نتیجه ذخیره شد. '
                       f'{self.points_saved} نقطهٔ موفق، {self.points_skipped} رکورد ردشده، {self.failed_files} فایل با خطا')
        else:
            return
        w.status.setText(message)
        w.log.appendPlainText(message)
