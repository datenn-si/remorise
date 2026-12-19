"""The launcher window.

One window, two tabs: start/stop the dev or production server
with a chosen character, and edit backend/.env (both layers).
The server runs as a child process whose output lands in the log
pane; closing the launcher stops it, so a server is never left
running invisibly behind a closed window.
"""

import os
import signal
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import core
from .fields import ENV_FIELDS, EnvField, validate_value

IS_WINDOWS = sys.platform == "win32"


class ProcessRunner(QObject):
    output = Signal(str)
    finished = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._process: subprocess.Popen | None = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, command: list[str], cwd: Path, env: dict[str, str]) -> None:
        creationflags = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0
        self._process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
            start_new_session=not IS_WINDOWS,
        )
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        process = self._process
        assert process is not None and process.stdout is not None
        for line in process.stdout:
            self.output.emit(line.rstrip("\n"))
        self.finished.emit(process.wait())

    def stop(self) -> None:
        process = self._process
        if process is None or process.poll() is not None:
            return
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/pid", str(process.pid), "/t", "/f"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                return


class ConnectionTester(QObject):
    """Runs the /models request off the UI thread and reports back."""

    finished = Signal(object)

    def start(self, base_url: str, key: str) -> None:
        def run() -> None:
            self.finished.emit(core.fetch_model_ids(base_url, key))

        threading.Thread(target=run, daemon=True).start()


class UpdateChecker(QObject):
    """Checks GitHub Releases off the UI thread and reports back."""

    finished = Signal(object)

    def start(self, root: Path) -> None:
        def run() -> None:
            try:
                self.finished.emit(core.check_for_update(root))
            except Exception:
                self.finished.emit(None)

        threading.Thread(target=run, daemon=True).start()


class UpdateDownloader(QObject):
    """Downloads the update archive off the UI thread."""

    progress = Signal(int, object)
    finished = Signal(object)

    def start(self, url: str, root: Path) -> None:
        def run() -> None:
            try:
                dest = core.download_update(
                    url, root, lambda done, total: self.progress.emit(done, total)
                )
                self.finished.emit(dest)
            except Exception as error:
                self.finished.emit(error)

        threading.Thread(target=run, daemon=True).start()


class EnvEditor(QWidget):
    """A form over backend/.env, grouped as docs/settings.md groups
    the fields. Empty means unset: the placeholder shows the
    default that applies then.
    """

    def __init__(self, root: Path) -> None:
        super().__init__()
        self._root = root
        self._inputs: dict[str, QLineEdit | QCheckBox | QComboBox] = {}
        self._dirty = False
        self._baseline: dict[str, str] = {}
        self._path_text = ""
        self._testing = False
        self._tester = ConnectionTester()
        self._tester.finished.connect(self._on_connection_tested)

        layout = QVBoxLayout(self)
        note = QLabel(
            "backend/.env を編集します。"
            "運用層の項目は、設定画面（データベース）で上書きされている場合そちらが優先されます。"
            "空欄は未設定で、プレースホルダの既定値が効きます。"
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_host = QWidget()
        form_layout = QVBoxLayout(form_host)
        groups: dict[str, QFormLayout] = {}
        for field in ENV_FIELDS:
            if field.group not in groups:
                box = QGroupBox(field.group)
                groups[field.group] = QFormLayout(box)
                form_layout.addWidget(box)
            groups[field.group].addRow(self._label(field), self._input(field))
            if field.key == "LLM_MODEL":
                groups[field.group].addRow(self._connection_test_row())
        form_layout.addStretch(1)
        scroll.setWidget(form_host)
        layout.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        self._status = QLabel()
        buttons.addWidget(self._status, 1)
        reload_button = QPushButton("再読み込み")
        reload_button.clicked.connect(self._reload_clicked)
        buttons.addWidget(reload_button)
        save_button = QPushButton("保存")
        save_button.clicked.connect(lambda: self.save())
        buttons.addWidget(save_button)
        layout.addLayout(buttons)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reload()

    def _label(self, field: EnvField) -> QLabel:
        text = f"{field.label}\n{field.key}"
        if field.required:
            text += "（必須）"
        label = QLabel(text)
        label.setToolTip(field.hint)
        return label

    def _input(self, field: EnvField) -> QWidget:
        if field.kind == "bool":
            checkbox = QCheckBox("有効")
            checkbox.toggled.connect(self._mark_dirty)
            self._inputs[field.key] = checkbox
            return checkbox
        if field.key == "LLM_MODEL":
            combo = QComboBox()
            combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            combo.lineEdit().setPlaceholderText(field.hint)
            combo.setToolTip(field.hint)
            combo.editTextChanged.connect(self._mark_dirty)
            self._inputs[field.key] = combo
            return combo
        line = QLineEdit()
        if field.default:
            line.setPlaceholderText(f"既定: {field.default}")
        elif field.hint:
            line.setPlaceholderText(field.hint)
        line.setToolTip(field.hint)
        line.textChanged.connect(self._mark_dirty)
        self._inputs[field.key] = line
        if not field.secret:
            return line
        line.setEchoMode(QLineEdit.EchoMode.Password)
        show = QCheckBox("表示")
        show.toggled.connect(
            lambda checked, edit=line: edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(line, 1)
        row.addWidget(show)
        return host

    def _connection_test_row(self) -> QWidget:
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        self._test_button = QPushButton("接続テスト")
        self._test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_button.clicked.connect(self._test_connection)
        row.addWidget(self._test_button)
        self._test_result = QLabel("入力中の接続先に問い合わせて、使えるモデル名を取得します。")
        self._test_result.setWordWrap(True)
        row.addWidget(self._test_result, 1)
        return host

    def _field_text(self, key: str) -> str:
        widget = self._inputs[key]
        if isinstance(widget, QComboBox):
            return widget.currentText().strip()
        if isinstance(widget, QLineEdit):
            return widget.text().strip()
        return ""

    def _test_connection(self) -> None:
        if self._testing:
            return
        base_url = self._field_text("LLM_BASE_URL")
        if not base_url:
            self._test_result.setText("先に接続先 URL を入力してください。")
            return
        self._testing = True
        self._test_button.setText("接続中…")
        self._test_result.setText("接続先に問い合わせています。")
        self._tester.start(base_url, self._field_text("LLM_API_KEY"))

    def _on_connection_tested(self, result: object) -> None:
        models, error = result
        self._testing = False
        self._test_button.setText("接続テスト")
        if error:
            self._test_result.setText(error)
            return
        combo = self._inputs["LLM_MODEL"]
        assert isinstance(combo, QComboBox)
        current = combo.currentText().strip()
        chosen = current or (models[0] if models else "")
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(models)
        combo.setCurrentText(chosen)
        combo.blockSignals(False)
        if chosen != current:
            self._mark_dirty()
        if models:
            self._test_result.setText(
                "接続できました。モデル名の候補に入れました: " + "、".join(models)
            )
        else:
            self._test_result.setText(
                "接続できましたが、モデル名が返りませんでした。モデル名は手で入力してください。"
            )

    def _mark_dirty(self) -> None:
        self._dirty = self.values() != self._baseline
        self._status.setText("未保存の変更があります" if self._dirty else self._path_text)

    def confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        answer = QMessageBox.question(
            self,
            "未保存の設定があります",
            "環境設定に未保存の変更があります。保存しますか？",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        self.reload()
        return True

    def _reload_clicked(self) -> None:
        if self.confirm_discard():
            self.reload()

    @property
    def dirty(self) -> bool:
        return self._dirty

    def values(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for field in ENV_FIELDS:
            widget = self._inputs[field.key]
            if isinstance(widget, QCheckBox):
                values[field.key] = "true" if widget.isChecked() else "false"
            elif isinstance(widget, QComboBox):
                values[field.key] = widget.currentText().strip()
            else:
                values[field.key] = widget.text().strip()
        return values

    def set_value(self, key: str, value: str) -> None:
        widget = self._inputs.get(key)
        if isinstance(widget, QComboBox):
            if widget.currentText() != value:
                widget.setCurrentText(value)
        elif isinstance(widget, QLineEdit) and widget.text() != value:
            widget.setText(value)

    def reload(self) -> None:
        stored = core.read_env(self._root)
        for field in ENV_FIELDS:
            widget = self._inputs[field.key]
            value = stored.get(field.key, "")
            if isinstance(widget, QCheckBox):
                effective = value or field.default
                widget.setChecked(effective.lower() in ("true", "1", "yes", "on"))
            elif isinstance(widget, QComboBox):
                widget.setCurrentText(value)
            else:
                widget.setText(value)
        self._baseline = self.values()
        self._dirty = False
        path = core.env_file_path(self._root)
        self._path_text = str(path) if path.is_file() else f"{path}（未作成）"
        self._status.setText(self._path_text)

    def errors(self) -> list[str]:
        values = self.values()
        found = [
            error
            for field in ENV_FIELDS
            if (error := validate_value(field, values[field.key])) is not None
        ]
        summary = _as_float(values.get("CONTEXT_SUMMARY_RATIO"), 0.75)
        target = _as_float(values.get("CONTEXT_TARGET_RATIO"), 0.55)
        if summary is not None and target is not None and target >= summary:
            found.append("要約後の目標比率は、要約を開始する比率より小さくしてください")
        affinity_min = _as_float(values.get("AFFINITY_MIN"), 0)
        affinity_max = _as_float(values.get("AFFINITY_MAX"), 200)
        if affinity_min is not None and affinity_max is not None and affinity_min > affinity_max:
            found.append("好感度の下限は上限以下にしてください")
        if values.get("REMORISE_CHARACTER_ID") and values.get("REMORISE_OFFICIAL_CHARACTER_ID"):
            found.append("ユーザーキャラクター ID と公式キャラクター ID は同時に指定できません")
        return found

    def save(self) -> bool:
        errors = self.errors()
        if errors:
            QMessageBox.warning(self, "設定を確認してください", "\n".join(errors))
            return False
        path = core.write_env(self.values(), self._root)
        self._baseline = self.values()
        self._dirty = False
        self._path_text = str(path)
        self._status.setText(f"保存しました: {path}")
        return True


def _as_float(value: str | None, default: float) -> float | None:
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError:
        return None


class LauncherWindow(QMainWindow):
    def __init__(self, root: Path = core.ROOT) -> None:
        super().__init__()
        self._root = root
        self._runner = ProcessRunner()
        self._runner.output.connect(self._append_log)
        self._runner.finished.connect(self._on_finished)
        self._restart_pending = False
        self._characters: list[core.CharacterInfo] = []

        self.setWindowTitle("Remorise ランチャー")
        self.resize(980, 720)

        self._env_editor = EnvEditor(root)
        env_values = core.read_env(root)
        self._data_directory = core.resolve_data_directory(env_values)
        self._settings = core.LauncherSettings.load(self._data_directory)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_launch_tab(), "起動")
        self._tabs.addTab(self._env_editor, "環境設定 (.env)")
        self._tab_index = 0
        self._tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(self._tabs)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_characters()
        self._sync_controls()
        if core.is_distribution(root):
            self._update_checker = UpdateChecker()
            self._update_checker.finished.connect(self._on_update_checked)
            self._update_checker.start(root)

    def _on_update_checked(self, result: object) -> None:
        if not result:
            return
        version, url = result  # type: ignore[misc]
        answer = QMessageBox.question(
            self,
            "更新があります",
            f"新しい版 v{version} があります。\n"
            "更新用アーカイブをダウンロードしますか？\n"
            "ダウンロード後、展開先フォルダの update を実行してください"
            "（データフォルダではありません）。",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._update_progress = QProgressDialog(
            "更新用アーカイブをダウンロードしています…", None, 0, 0, self
        )
        self._update_progress.setWindowTitle("ダウンロード中")
        self._update_progress.setCancelButton(None)
        self._update_progress.show()
        self._update_downloader = UpdateDownloader()
        self._update_downloader.progress.connect(self._on_update_progress)
        self._update_downloader.finished.connect(self._on_update_downloaded)
        self._update_downloader.start(url, self._root)

    def _on_update_progress(self, done: int, total: object) -> None:
        if total:
            self._update_progress.setMaximum(int(total))  # type: ignore[arg-type]
            self._update_progress.setValue(done)
        else:
            self._update_progress.setLabelText(
                f"更新用アーカイブをダウンロードしています… {done / 1024 / 1024:.1f} MB"
            )

    def _on_update_downloaded(self, result: object) -> None:
        self._update_progress.close()
        if isinstance(result, Exception):
            QMessageBox.warning(self, "ダウンロードに失敗しました", str(result))
            return
        QMessageBox.information(
            self,
            "ダウンロードが完了しました",
            f"{result.name} を保存しました。\n"  # type: ignore[union-attr]
            "ランチャーを閉じて、展開先フォルダの update を実行してください。",
        )

    def _on_tab_changed(self, index: int) -> None:
        if index == self._tab_index:
            return
        if self._tab_index == 1 and not self._env_editor.confirm_discard():
            self._tabs.setCurrentIndex(1)
            return
        self._tab_index = index

    def _build_launch_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        data_row = QHBoxLayout()
        data_row.addWidget(QLabel("データフォルダ"))
        self._data_input = QLineEdit(str(self._data_directory))
        self._data_input.editingFinished.connect(self._on_data_directory_changed)
        data_row.addWidget(self._data_input, 1)
        browse = QPushButton("参照…")
        browse.clicked.connect(self._browse_data_directory)
        data_row.addWidget(browse)
        rescan = QPushButton("再スキャン")
        rescan.clicked.connect(self._refresh_characters)
        data_row.addWidget(rescan)
        layout.addLayout(data_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self._character_list = QListWidget()
        self._character_list.setWordWrap(True)
        self._character_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._character_list.currentRowChanged.connect(lambda _row: self._sync_controls())
        splitter.addWidget(self._character_list)
        splitter.addWidget(self._build_server_panel())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.document().setMaximumBlockCount(2000)
        layout.addWidget(self._log, 1)
        return page

    def _build_server_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        mode_box = QGroupBox("サーバー")
        mode_layout = QVBoxLayout(mode_box)
        self._prod_radio = QRadioButton("本番（prod.py、ポート 8000）")
        self._dev_radio = QRadioButton("開発（dev.py、フロント 5173 / バックエンド 8000）")
        distribution = core.is_distribution(self._root)
        self._distribution = distribution
        self._prod_radio.setChecked(distribution or self._settings.mode == "prod")
        self._dev_radio.setChecked(not distribution and self._settings.mode == "dev")
        self._prod_radio.toggled.connect(lambda _checked: self._sync_controls())
        mode_layout.addWidget(self._prod_radio)
        mode_layout.addWidget(self._dev_radio)
        self._build_checkbox = QCheckBox("起動前にフロントエンドをビルドする（--build）")
        self._build_checkbox.setChecked(not distribution and self._settings.build_before_start)
        mode_layout.addWidget(self._build_checkbox)
        mode_box.setVisible(not distribution)
        layout.addWidget(mode_box)

        form = QFormLayout()
        self._host_input = QLineEdit(self._settings.host)
        self._host_input.setPlaceholderText(core.DEFAULT_HOST)
        self._host_input.textChanged.connect(lambda _text: self._sync_controls())
        form.addRow("ホスト", self._host_input)
        self._profile_input = QComboBox()
        self._profile_input.setEditable(True)
        self._profile_input.lineEdit().setPlaceholderText("デフォルト")
        self._set_profile_value(self._settings.profile)
        form.addRow("DB プロファイル", self._profile_input)
        layout.addLayout(form)

        self._warning = QLabel(
            "警告: このアプリには認証がありません。"
            "ループバック以外に待ち受けると、到達できる全員が会話と記憶を読めます。"
        )
        self._warning.setWordWrap(True)
        self._warning.setStyleSheet("color: #b45309;")
        layout.addWidget(self._warning)

        self._status_label = QLabel("停止中")
        layout.addWidget(self._status_label)

        buttons = QHBoxLayout()
        self._start_button = QPushButton("開始")
        self._start_button.clicked.connect(self._start)
        buttons.addWidget(self._start_button)
        self._stop_button = QPushButton("停止")
        self._stop_button.clicked.connect(self._stop)
        buttons.addWidget(self._stop_button)
        self._restart_button = QPushButton("再起動")
        self._restart_button.clicked.connect(self._restart)
        buttons.addWidget(self._restart_button)
        layout.addLayout(buttons)

        self._open_button = QPushButton("ブラウザで開く")
        self._open_button.clicked.connect(self._open_browser)
        layout.addWidget(self._open_button)
        layout.addStretch(1)
        return panel

    def _mode(self) -> str:
        return "dev" if self._dev_radio.isChecked() else "prod"

    def _selected_character(self) -> core.CharacterInfo | None:
        row = self._character_list.currentRow()
        if 0 <= row < len(self._characters):
            return self._characters[row]
        return None

    def _browse_data_directory(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "データフォルダを選択", str(self._data_directory)
        )
        if chosen:
            self._data_input.setText(chosen)
            self._on_data_directory_changed()

    def _on_data_directory_changed(self) -> None:
        text = self._data_input.text().strip()
        if not text:
            return
        self._data_directory = Path(text).expanduser()
        # The data folder lives in .env (the base layer), so the
        # choice survives even though launcher settings live inside
        # the folder itself.
        self._env_editor.set_value("REMORISE_DATA_DIR", str(self._data_directory))
        self._settings = core.LauncherSettings.load(self._data_directory)
        self._refresh_characters()

    def _refresh_characters(self) -> None:
        selected = self._selected_character()
        wanted = (
            (selected.official, selected.character_id)
            if selected
            else (self._settings.official, self._settings.character_id)
        )
        self._characters = core.scan_characters(self._root, self._data_directory)
        self._character_list.clear()
        for character in self._characters:
            item = QListWidgetItem(_character_text(character))
            if character.theme_hue is not None:
                item.setIcon(_hue_icon(character.theme_hue))
            else:
                item.setIcon(_empty_hue_icon())
            if character.error:
                item.setForeground(QColor("#b91c1c"))
            self._character_list.addItem(item)
        for row, character in enumerate(self._characters):
            if (character.official, character.character_id) == wanted:
                self._character_list.setCurrentRow(row)
                break
        else:
            if self._characters:
                self._character_list.setCurrentRow(0)
        self._sync_controls()

    def _sync_controls(self) -> None:
        running = self._runner.running
        character = self._selected_character()
        self._build_checkbox.setEnabled(
            not running and not self._distribution and self._mode() == "prod"
        )
        self._start_button.setEnabled(not running and character is not None and not character.error)
        self._stop_button.setEnabled(running)
        self._restart_button.setEnabled(running)
        self._open_button.setEnabled(running)
        self._warning.setVisible(not core.is_loopback_host(self._host_input.text()))
        profiles = (
            [profile for profile, _size in character.databases if profile] if character else []
        )
        current = self._profile_value()
        self._profile_input.clear()
        self._profile_input.addItem("（デフォルト）", "")
        for profile in profiles:
            self._profile_input.addItem(profile, profile)
        self._set_profile_value(current)
        if not running:
            self._status_label.setText("停止中")

    def _profile_value(self) -> str:
        index = self._profile_input.currentIndex()
        if index >= 0 and self._profile_input.itemText(index) == self._profile_input.currentText():
            return str(self._profile_input.itemData(index) or "")
        return self._profile_input.currentText().strip()

    def _set_profile_value(self, value: str) -> None:
        index = self._profile_input.findData(value)
        if index >= 0:
            self._profile_input.setCurrentIndex(index)
        else:
            self._profile_input.setCurrentText(value)

    def _collect_settings(self) -> core.LauncherSettings:
        character = self._selected_character()
        return core.LauncherSettings(
            mode=self._mode(),
            host=self._host_input.text().strip() or core.DEFAULT_HOST,
            profile=self._profile_value(),
            build_before_start=self._build_checkbox.isChecked(),
            character_id=character.character_id if character else "",
            official=character.official if character else True,
        )

    def _start(self) -> None:
        character = self._selected_character()
        if character is None or character.error:
            return
        host = self._host_input.text().strip()
        problems = [
            problem
            for problem in (
                core.validate_host(host),
                core.validate_profile(self._profile_value()),
            )
            if problem
        ]
        if problems:
            QMessageBox.warning(self, "起動設定を確認してください", "\n".join(problems))
            return
        if not core.is_loopback_host(host):
            answer = QMessageBox.question(
                self,
                "ネットワークに公開しますか？",
                f"{host} で待ち受けます。このアプリには認証がありません。\n"
                "到達できる全員が会話と記憶を読めます。続けますか？",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._env_editor.set_value("REMORISE_DATA_DIR", str(self._data_directory))
        if not self._env_editor.save():
            return
        self._settings = self._collect_settings()
        self._settings.save(self._data_directory)
        command = core.server_command(
            self._root,
            mode=self._settings.mode,
            host=self._settings.host,
            character=character,
            profile=self._settings.profile,
            build_before_start=self._settings.build_before_start,
        )
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        self._append_log(f"[launcher] {' '.join(command)}")
        try:
            self._runner.start(command, self._root, env)
        except OSError as error:
            QMessageBox.critical(self, "起動できませんでした", str(error))
            return
        self._status_label.setText(
            f"実行中: {character.display_name} / "
            f"プロフィール: {self._settings.profile or 'デフォルト'} / "
            f"{core.server_url(self._settings.mode, host)}"
        )
        self._sync_controls()

    def _stop(self) -> None:
        self._append_log("[launcher] 停止します")
        self._runner.stop()

    def _restart(self) -> None:
        self._restart_pending = True
        self._stop()

    def _on_finished(self, code: int) -> None:
        self._append_log(f"[launcher] サーバーが終了しました（コード {code}）")
        self._sync_controls()
        if self._restart_pending:
            self._restart_pending = False
            self._start()

    def _open_browser(self) -> None:
        webbrowser.open(core.server_url(self._mode(), self._host_input.text()))

    def _append_log(self, line: str) -> None:
        self._log.append(core.ansi_to_html(line))
        self._log.setCurrentCharFormat(QTextCharFormat())

    def closeEvent(self, event) -> None:
        if self._runner.running:
            answer = QMessageBox.question(
                self,
                "サーバーを停止しますか？",
                "サーバーが実行中です。ランチャーを閉じるとサーバーも停止します。",
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._runner.stop()
        if not self._env_editor.confirm_discard():
            event.ignore()
            return
        self._collect_settings().save(self._data_directory)
        event.accept()


def _character_text(character: core.CharacterInfo) -> str:
    lines = [
        f"{character.display_name}（{character.kind_label} / {character.character_id}）",
    ]
    if character.error:
        lines.append(character.error)
        return "\n".join(lines)
    if character.profile:
        lines.append(character.profile)
    details = [character.figure_label(), character.database_label()]
    if character.personality:
        details.append("・".join(character.personality))
    if character.has_terms:
        details.append("規約あり")
    lines.append(" | ".join(details))
    return "\n".join(lines)


def _hue_icon(hue: float) -> QIcon:
    pixmap = QPixmap(14, 14)
    pixmap.fill(QColor.fromHsvF((hue % 360) / 360.0, 0.55, 0.9))
    return QIcon(pixmap)


def _empty_hue_icon() -> QIcon:
    pixmap = QPixmap(14, 14)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setPen(QPen(QColor("#9ca3af")))
    painter.drawRect(0, 0, 13, 13)
    painter.end()
    return QIcon(pixmap)


def main(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    icon = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    window = LauncherWindow()
    window.show()
    return app.exec()
