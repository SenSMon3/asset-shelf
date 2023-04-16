import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from catalog import matches, save_note, scan
from PySide6.QtCore import QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

base = Path(__file__).resolve().parent
style = """
QWidget{font:14px 'Microsoft YaHei UI';color:#1d2940;background:#f6f7fa}
#rail,#rail QLabel{background:#172434;color:#ecf0fa} #rail #hint{color:#9cb0c5}
#rail QPushButton{background:transparent;color:#d0d8e6;border:none;text-align:left;padding:11px}
#rail QPushButton:checked{background:#324760;color:white;font-weight:600}
#rail QPushButton:hover{background:#253b54}
QPushButton,QComboBox,QLineEdit{border:1px solid #dfe3eb;border-radius:6px;padding:8px;background:white}
QPushButton:hover{border-color:#6b82a8}QPushButton:checked{background:#ffedc9;color:#894714}
#primary{background:#235bd7;color:white;border:none;padding:10px 15px;font-weight:600}
#title{font:bold 22px 'Microsoft YaHei UI'}#brand{font:bold 22px 'Segoe UI'}
#hint{font-size:12px;color:#65758b}#right,#right QLabel{background:white}
#right{border-left:1px solid #e3e6ee}
QListWidget{outline:none;border:0;background:#f6f7fa;font:13px 'Segoe UI'}
QListWidget::item{padding:5px;border:2px solid transparent;background:white;border-radius:8px}
QListWidget::item:selected{border-color:#3069dd;background:#e4ecff;color:#1b439d}
QListWidget::item:hover{border-color:#9cb1dc}
"""


class Worker(QThread):
    tick = Signal(int)

    def __init__(self, root, home):
        super().__init__()
        self.root = root
        self.home = home
        self.error = ""

    def run(self):
        try:
            self.rows, self.fresh, self.errors = scan(
                self.root, self.home, self.tick.emit, self.isInterruptionRequested
            )
            self.pairs = matches(self.rows)
        except Exception as e:
            self.error = str(e)


def column(layout, name, width, pad):
    w = QFrame()
    w.setObjectName(name)
    layout.addWidget(w)
    if width:
        w.setFixedWidth(width)
    v = QVBoxLayout(w)
    v.setContentsMargins(pad, pad, pad, pad)
    v.setSpacing(12)
    return v


def label(layout, value, role=""):
    obj = QLabel(value)
    obj.setObjectName(role)
    obj.setWordWrap(True)
    obj.setTextFormat(Qt.PlainText)
    layout.addWidget(obj)
    return obj


def button(layout, text, func, role=""):
    obj = QPushButton(text)
    obj.setObjectName(role)
    obj.clicked.connect(func)
    layout.addWidget(obj)
    return obj
