from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from filetoolkit.core.base import Operation, Param
from filetoolkit.ui.page_order import PageOrder


def muted_label(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return label


class FileList(QListWidget):
    """The chosen files. Drop files to add them, drag rows to change the order."""

    dropped = Signal(list)  # paths from outside the app
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.hint = ""
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for signal in (
            self.model().rowsInserted,
            self.model().rowsRemoved,
            self.model().rowsMoved,
            self.model().modelReset,
        ):
            signal.connect(self.changed)

    def paths(self) -> list[Path]:
        return [Path(self.item(row).data(Qt.ItemDataRole.UserRole)) for row in range(self.count())]

    def add(self, path: Path) -> None:
        item = QListWidgetItem(path.name)
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        item.setToolTip(str(path))
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)  # drop between rows, not on them
        self.addItem(item)

    def remove_selected(self) -> None:
        for item in self.selectedItems():
            self.takeItem(self.row(item))

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Delete:
            self.remove_selected()
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event) -> None:
        self._accept_files(event) or super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        self._accept_files(event) or super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        if self._accept_files(event):
            urls = event.mimeData().urls()
            self.dropped.emit([Path(url.toLocalFile()) for url in urls if url.isLocalFile()])
        else:
            super().dropEvent(event)

    def _accept_files(self, event) -> bool:
        if not event.mimeData().hasUrls():
            return False
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        return True

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.count() == 0:
            painter = QPainter(self.viewport())
            painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
            painter.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, self.hint)


class FilePicker(QWidget):
    """A field for the path of one file, with a button to choose it."""

    def __init__(self, path: str):
        super().__init__()
        self.path = QLineEdit(path)
        self.path.setClearButtonEnabled(True)
        button = QPushButton("Choose…")
        button.clicked.connect(self._choose)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.path)
        row.addWidget(button)

    def _choose(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Choose a file", self.path.text())
        if name:
            self.path.setText(str(Path(name)))

    def value(self) -> str:
        return self.path.text().strip().strip('"')  # Windows' "Copy as path" adds quotes


class OptionsForm(QWidget):
    """Input fields for an operation's parameters."""

    def __init__(self, operation: Operation, skip: tuple[str, ...] = ()):
        """skip: kinds of parameters to leave out."""
        super().__init__()
        self.fields: dict[str, QWidget] = {}
        self.params = {param.name: param for param in operation.params}
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for param in operation.params:
            if param.kind in skip:
                continue
            field = self.fields[param.name] = make_field(param)
            if isinstance(field, PageOrder):
                layout.addRow(muted_label("Drag the pages into the order you want."))
                layout.addRow(field)
                continue
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(field)
            column.addWidget(muted_label(param.help))
            label = param.label or param.name.replace("_", " ").capitalize()
            layout.addRow(label, column)

    def set_file(self, path: Path | None) -> None:
        """Tell the fields that show pages which PDF is chosen."""
        for field in self.fields.values():
            if isinstance(field, PageOrder):
                field.set_file(path)

    def shows_pages(self) -> bool:
        return any(isinstance(field, PageOrder) for field in self.fields.values())

    def values(self) -> dict[str, Any]:
        return {name: read_field(field) for name, field in self.fields.items()}

    def show_values(self, values: dict[str, Any]) -> None:
        """Show these values, and the defaults for the options they don't have.

        Passwords and page orders are never saved, so they stay as typed."""
        for name, field in self.fields.items():
            if self.params[name].kind not in ("password", "order"):
                write_field(field, values.get(name, self.params[name].default))


def make_field(param: Param) -> QWidget:
    if param.kind == "order":
        field = PageOrder()
    elif param.kind == "file":
        field = FilePicker(param.default or "")
    elif param.kind == "bool":
        field = QCheckBox()
        field.setChecked(bool(param.default))
    elif param.kind == "choice":
        field = QComboBox()
        field.addItems(param.choices)
        field.setCurrentText(param.default)
    else:
        field = QLineEdit("" if param.default is None else str(param.default))
        if param.kind == "pages":
            field.setPlaceholderText("1-3,5,8-end")
        elif param.kind == "password":  # readable while typing, to catch mistakes
            field.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
    return field


def write_field(field: QWidget, value: Any) -> None:
    if isinstance(field, FilePicker):
        field.path.setText(value or "")
    elif isinstance(field, QCheckBox):
        field.setChecked(bool(value))
    elif isinstance(field, QComboBox):
        field.setCurrentText(str(value))
    else:
        field.setText("" if value is None else str(value))


def read_field(field: QWidget) -> Any:
    if isinstance(field, (PageOrder, FilePicker)):
        return field.value()
    if isinstance(field, QCheckBox):
        return field.isChecked()
    if isinstance(field, QComboBox):
        return field.currentText()
    if field.echoMode() != QLineEdit.EchoMode.Normal:  # spaces can be part of a password
        return field.text()
    return field.text().strip()
