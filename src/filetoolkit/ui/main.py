"""Starts the desktop app."""

import ctypes
import logging
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from filetoolkit.core.app_files import start_logging
from filetoolkit.ui.window import Window


def main() -> int:
    start_logging()
    sys.excepthook = lambda *error: logging.critical("Unexpected error", exc_info=error)
    if sys.platform == "win32":  # so the taskbar shows our icon and not Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("filetoolkit")
    app = QApplication(sys.argv)
    app.setApplicationDisplayName("File Toolkit")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.ico"))))
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
