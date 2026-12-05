"""The settings screen: the default folder, and each tool's file name ending and options."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from filetoolkit.core.app_files import UNSAVED, save_settings
from filetoolkit.core.base import Operation, ToolkitError
from filetoolkit.ui.widgets import OptionsForm, muted_label


class SettingsDialog(QDialog):
    """Shows the current settings. Saving keeps only what differs from the built-in ones."""

    def __init__(
        self,
        current: dict[str, Operation],
        built_in: dict[str, Operation],
        output_dir: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(780, 600)
        self.built_in = built_in
        self.suffixes: dict[str, QLineEdit] = {}
        self.forms: dict[str, OptionsForm] = {}

        self.output_dir = QLineEdit(output_dir)
        self.output_dir.setPlaceholderText("Next to the first file")
        self.output_dir.setClearButtonEnabled(True)
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choose_output_dir)
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Save results in"))
        folder_row.addWidget(self.output_dir)
        folder_row.addWidget(choose)

        self.tools = QListWidget()
        self.tools.setFixedWidth(180)
        self.pages = QStackedWidget()
        for id, operation in current.items():
            item = QListWidgetItem(operation.name)
            item.setData(Qt.ItemDataRole.UserRole, id)
            self.tools.addItem(item)
            self.pages.addWidget(self._page(operation))
        self.tools.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.tools.setCurrentRow(0)
        tools_row = QHBoxLayout()
        tools_row.addWidget(self.tools)
        tools_row.addWidget(self.pages, stretch=1)

        self.error = QLabel()
        self.error.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        restore = buttons.addButton("Restore this tool", QDialogButtonBox.ButtonRole.ResetRole)
        restore.setToolTip("Put back the built-in options of the tool on the left")
        restore.clicked.connect(self.restore)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(folder_row)
        layout.addWidget(muted_label("New default options for each tool. They apply as soon as you save."))
        layout.addLayout(tools_row, stretch=1)
        layout.addWidget(self.error)
        layout.addWidget(buttons)

    def _page(self, operation: Operation) -> QWidget:
        suffix = self.suffixes[operation.id] = QLineEdit(operation.suffix)
        form = self.forms[operation.id] = OptionsForm(operation, skip=UNSAVED)
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(suffix)
        column.addWidget(muted_label("Added to the names of new files, as in report_compressed.pdf."))
        form.layout().insertRow(0, "File name ending", column)  # lined up with the options
        form.setContentsMargins(9, 9, 9, 9)
        scroll = QScrollArea()  # some tools have many options
        scroll.setWidgetResizable(True)
        scroll.setWidget(form)
        return scroll

    def restore(self) -> None:
        index = self.tools.currentRow()
        id = self.tools.item(index).data(Qt.ItemDataRole.UserRole)
        old = self.pages.widget(index)
        self.pages.insertWidget(index, self._page(self.built_in[id]))
        self.pages.removeWidget(old)
        old.deleteLater()
        self.pages.setCurrentIndex(index)

    def values(self) -> dict[str, dict]:
        return {
            id: {"suffix": self.suffixes[id].text().strip()} | form.values()
            for id, form in self.forms.items()
        }

    def accept(self) -> None:
        try:
            save_settings(self.output_dir.text(), self.values(), self.built_in)
        except (ToolkitError, OSError) as error:
            self.error.setText(str(error))
            return
        super().accept()

    def _choose_output_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save results in", self.output_dir.text())
        if folder:
            self.output_dir.setText(str(Path(folder)))
