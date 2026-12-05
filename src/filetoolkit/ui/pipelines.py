"""The pipeline editor: tools in a row, each with its default options or a set of saved ones."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from filetoolkit.core.base import Operation, ToolkitError
from filetoolkit.core.pipeline import can_be_a_step, delete_pipeline, pipeline_specs, save_pipeline
from filetoolkit.core.saved_options import saved_names
from filetoolkit.ui.widgets import muted_label

DEFAULT_OPTIONS = "Default options"


class StepRow(QWidget):
    def __init__(self, tools: dict[str, Operation], tool: str = "", saved: str = ""):
        super().__init__()
        self.tool = QComboBox()
        for id, operation in tools.items():
            if can_be_a_step(operation):
                self.tool.addItem(f"{operation.name} ({operation.category})", id)
        self.saved = QComboBox()
        self.remove = QPushButton("Remove")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.tool, stretch=2)
        row.addWidget(self.saved, stretch=1)
        row.addWidget(self.remove)
        self.tool.currentIndexChanged.connect(lambda: self._fill_saved(""))
        if tool:
            self.tool.setCurrentIndex(max(self.tool.findData(tool), 0))
        self._fill_saved(saved)

    def _fill_saved(self, saved: str) -> None:
        self.saved.clear()
        self.saved.addItem(DEFAULT_OPTIONS, "")
        for name in saved_names(self.tool.currentData()):
            self.saved.addItem(name, name)
        self.saved.setCurrentIndex(max(self.saved.findData(saved), 0))

    def value(self) -> dict:
        return {"tool": self.tool.currentData(), "saved": self.saved.currentData()}


class PipelineDialog(QDialog):
    """Afterwards, `changed` says whether a pipeline was saved or deleted."""

    def __init__(self, tools: dict[str, Operation], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Pipelines")
        self.resize(780, 480)
        self.tools = tools
        self.changed = False
        self.current = ""  # the saved name of the pipeline being edited; empty for a new one

        self.pipelines = QListWidget()
        self.pipelines.setFixedWidth(180)
        self.pipelines.currentItemChanged.connect(lambda item, _: item and self.show_pipeline(item.data(Qt.ItemDataRole.UserRole)))

        self.name = QLineEdit()
        self.name.setPlaceholderText("Such as Scan cleanup")
        self.rows = QVBoxLayout()
        add = QPushButton("Add step")
        add.clicked.connect(lambda: self.add_step())
        add_row = QHBoxLayout()
        add_row.addWidget(add)
        add_row.addStretch()

        editor = QVBoxLayout()
        editor.addWidget(QLabel("Name"))
        editor.addWidget(self.name)
        editor.addWidget(muted_label(
            "Steps run in order, each on the files the one before made. Only the last step saves files "
            "in the output folder. To give a step other options, save them in its tool first."
        ))
        editor.addLayout(self.rows)
        editor.addLayout(add_row)
        editor.addStretch()
        top = QHBoxLayout()
        top.addWidget(self.pipelines)
        top.addLayout(editor, stretch=1)

        self.message = QLabel()
        self.message.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.save_button = buttons.addButton("Save pipeline", QDialogButtonBox.ButtonRole.ActionRole)
        self.delete_button = buttons.addButton("Delete pipeline", QDialogButtonBox.ButtonRole.ActionRole)
        self.save_button.clicked.connect(self.save)
        self.delete_button.clicked.connect(self.delete)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(top, stretch=1)
        layout.addWidget(self.message)
        layout.addWidget(buttons)
        self._fill_list("")

    def _fill_list(self, select: str) -> None:
        self.pipelines.clear()
        new = QListWidgetItem("New pipeline")
        new.setData(Qt.ItemDataRole.UserRole, "")
        self.pipelines.addItem(new)
        for name in pipeline_specs():
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.pipelines.addItem(item)
            if name == select:
                self.pipelines.setCurrentItem(item)
        if not self.pipelines.currentItem():
            self.pipelines.setCurrentRow(0)

    def show_pipeline(self, name: str) -> None:
        self.current = name
        self.name.setText(name)
        while self.rows.count():
            old = self.rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        steps = pipeline_specs().get(name) if name else None
        for step in steps if isinstance(steps, list) else [{}]:
            step = step if isinstance(step, dict) else {}
            self.add_step(step.get("tool", ""), step.get("saved", ""))
        self.delete_button.setEnabled(bool(name))
        self.message.clear()

    def add_step(self, tool: str = "", saved: str = "") -> StepRow:
        row = StepRow(self.tools, tool, saved)
        row.remove.clicked.connect(lambda: self._remove(row))
        self.rows.addWidget(row)
        return row

    def _remove(self, row: StepRow) -> None:
        self.rows.removeWidget(row)
        row.hide()
        row.deleteLater()

    def steps(self) -> list[dict]:
        return [self.rows.itemAt(index).widget().value() for index in range(self.rows.count())]

    def save(self) -> None:
        try:
            name = save_pipeline(self.name.text(), self.steps(), self.tools, self.current)
        except (ToolkitError, OSError) as error:
            self.message.setText(str(error))
            return
        self.changed = True
        self._fill_list(name)
        self.message.setText(f"Saved. {name} is in the window's list, under Pipelines.")

    def delete(self) -> None:
        try:
            delete_pipeline(self.current)
        except (ToolkitError, OSError) as error:
            self.message.setText(str(error))
            return
        self.changed = True
        self._fill_list("")
        self.message.setText("Deleted.")
