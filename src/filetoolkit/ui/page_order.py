import threading
from contextlib import suppress
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListView,
    QListWidget,
    QListWidgetItem,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

from filetoolkit.core.pdf import open_pdf
from filetoolkit.core.pdfium import thumbnail


class PageOrder(QListWidget):
    """Page thumbnails to drag into a new order. Only visible pages are rendered."""

    rendered = Signal(str, int, QImage)  # file, page index, picture

    def __init__(self):
        super().__init__()
        self.path: Path | None = None
        self.pages: list[QListWidgetItem] = []  # in the original order
        self.requested: set[int] = set()
        self.busy = False
        # Qt's icon mode would move pictures around freely instead of changing the order.
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setIconSize(QSize(110, 140))
        self.setItemDelegate(PictureAboveText(self))
        self.setMinimumHeight(200)
        self.rendered.connect(self._show_thumbnail)
        self.verticalScrollBar().valueChanged.connect(self._render_next)

    def set_file(self, path: Path | None) -> None:
        if path == self.path:
            return
        self.path = None
        self.pages = []
        self.requested = set()
        self.clear()
        if path is None:
            return
        with open_pdf(path) as pdf:
            count = len(pdf.pages)
        self.path = path
        for index in range(count):
            item = QListWidgetItem(str(index + 1))
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setSizeHint(QSize(130, 172))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            self.addItem(item)
            self.pages.append(item)
        self._render_next()

    def value(self) -> str:
        return ",".join(self.item(row).text() for row in range(self.count()))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._render_next()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._render_next()

    def _render_next(self) -> None:
        index = None if self.busy or not self.isVisible() else self._next_visible_page()
        if index is None:
            return
        self.busy = True
        self.requested.add(index)
        size = self.iconSize() * self.devicePixelRatio()
        threading.Thread(target=self._render, args=(self.path, index, size), daemon=True).start()

    def _next_visible_page(self) -> int | None:
        for row in range(self.count()):
            item = self.item(row)
            area = self.visualItemRect(item)
            if area.top() > self.viewport().height():
                return None
            index = item.data(Qt.ItemDataRole.UserRole)
            if area.bottom() >= 0 and index not in self.requested:
                return index
        return None

    def _render(self, path: Path, index: int, size: QSize) -> None:
        try:
            picture = thumbnail(path, index, size.width(), size.height())
            width, height = picture.size
            image = QImage(
                picture.tobytes(), width, height, width * 3, QImage.Format.Format_RGB888
            ).copy()
        except Exception:  # the page number alone is enough to reorder
            image = QImage()
        with suppress(RuntimeError):  # the window was closed in the meantime
            self.rendered.emit(str(path), index, image)

    def _show_thumbnail(self, path: str, index: int, image: QImage) -> None:
        self.busy = False
        if self.path and path == str(self.path) and not image.isNull():
            image.setDevicePixelRatio(self.devicePixelRatio())
            self.pages[index].setIcon(QIcon(QPixmap.fromImage(image)))
        self._render_next()


class PictureAboveText(QStyledItemDelegate):
    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        option.decorationPosition = QStyleOptionViewItem.Position.Top
        option.decorationAlignment = Qt.AlignmentFlag.AlignCenter
        option.displayAlignment = Qt.AlignmentFlag.AlignCenter
