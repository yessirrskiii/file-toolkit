"""A page on which to drag a signature where it should go."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from filetoolkit.core.pdfium import open_document, picture
from filetoolkit.operations.sign import POINTS_PER_CM, preview

VIEW_SIZE = 720  # pixels for the longer side of the page
MARGIN = 28  # points, where the signature starts if no place is given


class PlaceDialog(QDialog):
    """Shows one page. The scene's units are points, from the page's top-left corner."""

    def __init__(self, path: Path, index: int, count: int, params: dict[str, Any], parent=None):
        """params: image, text, clear_white, width, and x and y in cm or None."""
        super().__init__(parent)
        self.setWindowTitle(f"Place the signature on {path.name}")
        self.params = dict(params)
        with open_document(path) as pdf:
            # The size as the reader sees it, whatever the page's rotation
            width, height = picture(pdf, index, 1).size
            self.zoom = VIEW_SIZE / max(width, height)
            page = picture(pdf, index, self.zoom * self.devicePixelRatioF())
        self.page_rect = QRectF(0, 0, width, height)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(self.page_rect)
        background = self.scene.addPixmap(QPixmap.fromImage(to_qimage(page)))
        background.setScale(1 / (self.zoom * self.devicePixelRatioF()))
        background.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        border = self.scene.addRect(self.page_rect)
        border.setPen(self.palette().mid().color())
        self.signature = Signature(self)
        self.scene.addItem(self.signature)

        self.view = QGraphicsView(self.scene)
        self.view.scale(self.zoom, self.zoom)
        self.view.setFixedSize(round(width * self.zoom) + 4, round(height * self.zoom) + 4)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.width_box = QDoubleSpinBox()
        self.width_box.setRange(0.5, 30)
        self.width_box.setSingleStep(0.25)
        self.width_box.setSuffix(" cm")
        self.width_box.setValue(params["width"])
        self.width_box.valueChanged.connect(self._resize)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        width_row = QHBoxLayout()
        width_row.addWidget(QLabel("Width"))
        width_row.addWidget(self.width_box)
        width_row.addStretch()
        width_row.addWidget(buttons)

        column = QVBoxLayout(self)
        hint = "Drag the signature where you want it. Scroll over it to make it bigger or smaller."
        if count > 1:
            hint += f"\nThis is page {index + 1}. It goes in the same place on every page you sign."
        label = QLabel(hint)
        label.setWordWrap(True)
        column.addWidget(label)
        column.addWidget(self.view, alignment=Qt.AlignmentFlag.AlignCenter)
        column.addLayout(width_row)

        self._resize()
        if params.get("x") is None or params.get("y") is None:
            rect = self.signature.boundingRect()
            corner = QPointF(width - MARGIN - rect.width(), height - MARGIN - rect.height())
        else:
            corner = QPointF(params["x"] * POINTS_PER_CM, params["y"] * POINTS_PER_CM)
        self.signature.setPos(corner)

    def _resize(self) -> None:
        self.params["width"] = self.width_box.value()
        scale = self.zoom * self.devicePixelRatioF()
        self.signature.setPixmap(QPixmap.fromImage(to_qimage(preview(self.params, scale))))
        self.signature.setScale(1 / scale)
        self.signature.setPos(self.signature.pos())  # back inside the page if it grew past it

    def place(self) -> dict[str, float]:
        """Where the signature is, in cm, rounded as the fields show it."""
        position = self.signature.pos()
        return {
            "x": round(position.x() / POINTS_PER_CM, 2),
            "y": round(position.y() / POINTS_PER_CM, 2),
            "width": round(self.width_box.value(), 2),
        }


class Signature(QGraphicsPixmapItem):
    def __init__(self, dialog: PlaceDialog):
        super().__init__()
        self.dialog = dialog
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def size(self) -> tuple[float, float]:
        """In points."""
        rect = self.boundingRect()
        return rect.width() * self.scale(), rect.height() * self.scale()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            page = self.dialog.page_rect
            width, height = self.size()
            return QPointF(
                max(0, min(value.x(), page.width() - width)),
                max(0, min(value.y(), page.height() - height)),
            )
        return super().itemChange(change, value)

    def wheelEvent(self, event) -> None:
        box = self.dialog.width_box
        box.setValue(box.value() + (box.singleStep() if event.delta() > 0 else -box.singleStep()))
        event.accept()


def to_qimage(image) -> QImage:
    """A Pillow picture, RGB or RGBA, as a QImage."""
    if image.mode == "RGBA":
        pixel_format, channels = QImage.Format.Format_RGBA8888, 4
    else:
        image, pixel_format, channels = image.convert("RGB"), QImage.Format.Format_RGB888, 3
    width, height = image.size
    return QImage(image.tobytes(), width, height, width * channels, pixel_format).copy()
