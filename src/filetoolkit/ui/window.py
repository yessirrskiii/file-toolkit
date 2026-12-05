"""The main window. Its list of operations and their options come from the registry."""

import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from filetoolkit.core import deps
from filetoolkit.core.app_files import apply_settings, log_file
from filetoolkit.core.base import Operation, ToolkitError
from filetoolkit.core.files import EXTENSIONS, expand, fits
from filetoolkit.core.pipeline import Pipeline, load_pipelines
from filetoolkit.core.registry import load_operations
from filetoolkit.core.saved_options import delete_options, savable, save_options, saved_names, saved_values
from filetoolkit.ui.job import Job
from filetoolkit.ui.pipelines import PipelineDialog
from filetoolkit.ui.settings import SettingsDialog
from filetoolkit.ui.widgets import FileList, OptionsForm, muted_label

CHOOSE = "Choose…"  # first item of the saved options list

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("File Toolkit")
        self.resize(860, 730)
        self.job: Job | None = None
        self.outputs: list[Path] = []
        settings_error = self._load()

        layout = QHBoxLayout(self)
        layout.addLayout(self._build_sidebar())
        layout.addLayout(self._build_main_area(), stretch=1)
        self._fill_sidebar("")
        self._fill_forms()
        self.output_dir.setText(self.default_output_dir)

        self.sidebar.currentItemChanged.connect(lambda *_: self._show_operation())
        self.sidebar.setCurrentRow(1)  # row 0 is a category title
        if settings_error:
            self.status.setText(settings_error)

    def _load(self) -> str:
        """Load the tools with the saved settings, then the pipelines. Returns the problems, if any."""
        self.operations = load_operations()
        try:
            output_dir = apply_settings(self.operations)
        except ToolkitError as error:
            self.default_output_dir = ""
            return str(error)
        self.default_output_dir = str(output_dir or "")
        pipelines, problems = load_pipelines(self.operations)
        self.operations |= pipelines
        return "\n".join(problems)

    def tools(self) -> dict[str, Operation]:
        """The built-in tools, without the pipelines."""
        return {id: op for id, op in self.operations.items() if not isinstance(op, Pipeline)}

    # Building the window

    def _build_sidebar(self) -> QVBoxLayout:
        self.sidebar = QListWidget()
        column = QVBoxLayout()
        self.sidebar.setFixedWidth(180)
        column.addWidget(self.sidebar)
        self.pipelines_button = self._button("Pipelines…", self.open_pipelines)
        self.settings_button = self._button("Settings", self.open_settings)
        column.addWidget(self.pipelines_button)
        column.addWidget(self.settings_button)
        column.addWidget(self._button("Log file", lambda: open_path(log_file())))
        return column

    def _fill_sidebar(self, select: str) -> None:
        """List the tools by category, and choose the one with the id select, if it is there."""
        self.sidebar.blockSignals(True)
        self.sidebar.clear()
        by_category: dict[str, list[Operation]] = {}
        for operation in self.operations.values():
            by_category.setdefault(operation.category, []).append(operation)
        for category, operations in by_category.items():
            title = QListWidgetItem(category)
            title.setFlags(Qt.ItemFlag.NoItemFlags)
            self.sidebar.addItem(title)
            for operation in operations:
                item = QListWidgetItem(f"   {operation.name}")
                item.setData(Qt.ItemDataRole.UserRole, operation.id)
                self.sidebar.addItem(item)
                if operation.id == select:
                    self.sidebar.setCurrentItem(item)
        self.sidebar.blockSignals(False)

    def _build_main_area(self) -> QVBoxLayout:
        self.title = QLabel()
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.7)
        self.title.setFont(font)
        self.description = muted_label()

        self.files = FileList()
        self.files.dropped.connect(self.add_files)
        self.files.changed.connect(self._update_run_button)

        self.file_buttons = QWidget()
        file_row = QHBoxLayout(self.file_buttons)
        file_row.setContentsMargins(0, 0, 0, 0)
        file_row.addWidget(self._button("Add files…", self._choose_files))
        file_row.addWidget(self._button("Add folder…", self._choose_folder))
        file_row.addWidget(self._button("Remove selected", self.files.remove_selected))
        file_row.addWidget(self._button("Clear", self.files.clear))
        file_row.addStretch()

        self.saved = QComboBox()
        self.saved.setMinimumWidth(200)
        self.saved.activated.connect(lambda: self.use_saved(self.saved.currentData()))
        self.saved_row = QWidget()
        saved_row = QHBoxLayout(self.saved_row)
        saved_row.setContentsMargins(0, 0, 0, 0)
        saved_row.addWidget(QLabel("Saved options"))
        saved_row.addWidget(self.saved)
        saved_row.addWidget(self._button("Save as…", self._ask_saved_name))
        self.delete_saved_button = self._button("Delete", lambda: self.delete_saved(self.saved.currentData()))
        saved_row.addWidget(self.delete_saved_button)
        saved_row.addStretch()

        self.forms: dict[str, OptionsForm] = {}
        self.form_area = QWidget()
        self.form_column = QVBoxLayout(self.form_area)
        self.form_column.setContentsMargins(0, 0, 0, 0)

        self.output_dir = QLineEdit()
        self.output_dir.setPlaceholderText("Next to the first file")
        self.output_dir.setClearButtonEnabled(True)
        output_row = QHBoxLayout()
        output_row.addWidget(QLabel("Save in"))
        output_row.addWidget(self.output_dir)
        output_row.addWidget(self._button("Choose…", self._choose_output_dir))

        self.progress = QProgressBar()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.open_button = self._button("Open", lambda: open_path(self.outputs[0]))
        self.folder_button = self._button("Show in folder", lambda: show_in_folder(self.outputs[0]))
        self.cancel_button = self._button("Cancel", self._cancel)
        self.run_button = self._button("", self.start)
        self.run_button.setDefault(True)
        self.run_button.setMinimumWidth(120)
        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self.status, stretch=1)
        for button in (self.open_button, self.folder_button, self.cancel_button, self.run_button):
            bottom_row.addWidget(button)

        column = QVBoxLayout()
        column.setSpacing(10)
        column.addWidget(self.title)
        column.addWidget(self.description)
        column.addWidget(self.files, stretch=1)
        column.addWidget(self.file_buttons)
        column.addWidget(self.saved_row)
        column.addWidget(self.form_area)
        column.addLayout(output_row)
        column.addWidget(self.progress)
        column.addLayout(bottom_row)
        self._show_result([])
        self._show_running(False)
        return column

    def _fill_forms(self) -> None:
        """One options form per tool. Only the chosen tool's form is shown."""
        for form in self.forms.values():
            self.form_column.removeWidget(form)
            form.deleteLater()
        self.forms = {id: OptionsForm(operation) for id, operation in self.operations.items()}
        for form in self.forms.values():
            form.hide()
            self.form_column.addWidget(form)

    def _button(self, text: str, action) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(lambda: action())
        return button

    # Choosing an operation and files

    @property
    def operation(self) -> Operation:
        item = self.sidebar.currentItem()
        id = item.data(Qt.ItemDataRole.UserRole) if item else None
        return self.operations[id] if id in self.operations else next(iter(self.operations.values()))

    def _show_operation(self) -> None:
        operation = self.operation
        self.title.setText(operation.name)
        self.description.setText(operation.description)
        self.run_button.setText(operation.name)
        self.files.hint = f"Drop {operation.input_kind.value} files here"
        self.files.viewport().update()
        for form in self.forms.values():  # first, because two forms at once make the window grow
            form.hide()
        self.forms[operation.id].setVisible(bool(operation.params))
        self.form_area.setVisible(bool(operation.params))  # empty, it would still take space
        self.saved_row.setVisible(savable(operation))
        self._fill_saved("")
        # Pages need the space more than a list with one file does.
        self.files.setMaximumHeight(60 if self.forms[operation.id].shows_pages() else 16777215)
        self._update_run_button()

    def add_files(self, paths: list[Path]) -> None:
        """Add files, and the files inside folders. A tool that takes one file starts afresh."""
        operation = self.operation
        kind = operation.input_kind
        found, problems = [], []
        for path in paths:
            try:
                found += expand([path], kind)
            except ToolkitError as error:  # a folder without such files
                problems.append(str(error))
        good = [path for path in found if fits(path, kind) and path.is_file()]
        wrong_kind = any(not fits(path, kind) for path in self.files.paths())
        if good and (wrong_kind or (operation.max_inputs == 1 and not operation.batch)):
            self.files.clear()
        for path in good:
            self.files.add(path)
        skipped = [path.name for path in found if path not in good]
        if skipped:
            problems.append(f"This only takes {kind.value} files. Skipped: {', '.join(skipped)}")
        if problems:
            self.status.setText("\n".join(problems))

    def _choose_files(self) -> None:
        kind = self.operation.input_kind
        pattern = " ".join(f"*{extension}" for extension in EXTENSIONS[kind])
        names, _ = QFileDialog.getOpenFileNames(self, "Add files", "", f"{kind.value} files ({pattern})")
        self.add_files([Path(name) for name in names])

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add the files of a folder")
        if folder:
            self.add_files([Path(folder)])

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save in", self.output_dir.text())
        if folder:
            self.output_dir.setText(str(Path(folder)))

    def _update_run_button(self) -> None:
        problem = self._problem()
        try:
            self.forms[self.operation.id].set_file(None if problem else self.files.paths()[0])
        except ToolkitError as error:
            problem = str(error)
        self.run_button.setEnabled(not problem)
        self._show_result([])
        self.status.setText(problem)

    def _problem(self) -> str:
        """Say what is missing before the operation can run."""
        operation, count = self.operation, self.files.count()
        missing = deps.missing(operation.requires)
        if missing:
            return " ".join(dep.hint for dep in missing)
        if count < operation.min_inputs:
            files = "file" if operation.min_inputs == 1 else "files"
            return f"Add at least {operation.min_inputs} {operation.input_kind.value} {files}."
        several_allowed = operation.max_inputs is None or (operation.max_inputs == 1 and operation.batch)
        if not several_allowed and count > operation.max_inputs:
            return f"{operation.name} takes {operation.max_inputs} file at a time. Remove the others."
        if any(not fits(path, operation.input_kind) for path in self.files.paths()):
            return f"{operation.name} only takes {operation.input_kind.value} files."
        return ""

    # Running

    def start(self) -> None:
        folder = self.output_dir.text().strip()
        params = self.forms[self.operation.id].values()
        self.job = Job(self.operation, self.files.paths(), params, Path(folder) if folder else None)
        self.job.progressed.connect(self._show_progress)
        self.job.finished.connect(self._finish)
        self._show_result([])
        self._show_running(True)
        self.progress.setValue(0)
        self.job.start()

    def _cancel(self) -> None:
        self.job.cancel()
        self.cancel_button.setEnabled(False)
        self.status.setText("Cancelling…")

    def _show_progress(self, percent: int, message: str) -> None:
        self.progress.setValue(percent)
        if self.cancel_button.isEnabled():
            self.status.setText(message)

    def _finish(self) -> None:
        self._show_running(False)
        result = self.job.result
        if result is None:
            self.status.setText(self.job.error)
            return
        count = len(result.outputs)
        created = f"Created {count} files" if count > 1 else ""
        if count == 1:
            created = f"Created {result.outputs[0].name}"
        self.status.setText("\n".join(filter(None, (created, result.message))))
        self._show_result(result.outputs)

    def _show_running(self, running: bool) -> None:
        self.progress.setVisible(running)
        self.cancel_button.setVisible(running)
        self.cancel_button.setEnabled(running)
        self.run_button.setVisible(not running)
        self.sidebar.setEnabled(not running)
        self.settings_button.setEnabled(not running)
        self.pipelines_button.setEnabled(not running)
        self.saved_row.setEnabled(not running)
        self.files.setEnabled(not running)
        self.file_buttons.setEnabled(not running)

    def _show_result(self, outputs: list[Path]) -> None:
        self.outputs = outputs
        self.open_button.setVisible(len(outputs) == 1)
        self.folder_button.setVisible(bool(outputs))

    def closeEvent(self, event) -> None:
        if self.job and self.job.isRunning():
            self.job.cancel()
            self.job.wait()
        super().closeEvent(event)

    # Saved options

    def _fill_saved(self, select: str) -> None:
        self.saved.clear()
        self.saved.addItem(CHOOSE, "")
        for name in saved_names(self.operation.id):
            self.saved.addItem(name, name)
        self.saved.setCurrentIndex(max(self.saved.findData(select), 0))
        self.delete_saved_button.setEnabled(bool(select))

    def use_saved(self, name: str) -> None:
        """Fill the options form with a set of saved options."""
        self.delete_saved_button.setEnabled(bool(name))
        if not name:
            return
        try:
            values = saved_values(self.operation, name)
        except ToolkitError as error:
            self.status.setText(str(error))
            return
        self.forms[self.operation.id].show_values(values)
        self.status.setText(f"Using the saved options {name}.")

    def _ask_saved_name(self) -> None:
        name, ok = QInputDialog.getText(self, "Save options", "Name for these options:", text=self.saved.currentData())
        if ok:
            self.save_saved(name)

    def save_saved(self, name: str) -> None:
        try:
            name = save_options(self.operation, name, self.forms[self.operation.id].values())
        except (ToolkitError, OSError) as error:
            self.status.setText(str(error))
            return
        self._fill_saved(name)
        self.status.setText(f"Saved the options as {name}.")

    def delete_saved(self, name: str) -> None:
        try:
            delete_options(self.operation, name)
        except (ToolkitError, OSError) as error:
            self.status.setText(str(error))
            return
        self._fill_saved("")
        self.status.setText(f"Deleted the saved options {name}.")

    # Settings and pipelines

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.tools(), load_operations(), self.default_output_dir, self)
        if dialog.exec():
            self.reload_settings("Settings saved.")

    def open_pipelines(self) -> None:
        dialog = PipelineDialog(self.tools(), self)
        dialog.exec()
        if dialog.changed:
            self.reload_settings("Pipelines saved.")

    def reload_settings(self, message: str = "Settings saved.") -> None:
        """Use the settings just saved, without restarting. Typed options go back to the new defaults."""
        current = self.operation.id
        error = self._load()
        self._fill_forms()
        self._fill_sidebar(current)
        if not self.sidebar.currentItem():  # a pipeline that was deleted
            self.sidebar.setCurrentRow(1)
        self.output_dir.setText(self.default_output_dir)
        self._show_operation()
        self.status.setText(error or message)


def open_path(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def show_in_folder(path: Path) -> None:
    subprocess.Popen(f'explorer /select,"{path}"')

