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


class Shelf(QWidget):
    def __init__(self, root, home, shot=None):
        super().__init__()
        self.setWindowTitle("Asset Shelf")
        self.resize(1360, 834)
        self.setMinimumSize(940, 695)
        self.home = home
        self.shot = shot
        self.mode = 0
        self.rows = []
        self.pairs = {}
        self.root = root
        self.ready = False
        self.setStyleSheet(style)
        main = QHBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        left = column(main, "rail", 188, 17)
        left.addSpacing(6)
        label(left, "Asset Shelf", "brand")
        label(left, "本地素材库     /     01", "hint")
        left.addSpacing(19)
        self.tabs = [
            button(left, name, lambda _, j=j: self.switch(j))
            for j, name in enumerate(["全部图片", "重复与相似", "我的收藏"])
        ]
        for b in self.tabs:
            b.setCheckable(True)
        left.addSpacing(25)
        label(left, "筛选条件", "hint")
        self.fmt, self.shape, self.widths, self.weight = [QComboBox() for _ in range(4)]
        for box, options in [
            (self.fmt, ["全部格式"]),
            (self.shape, ["全部比例", "横图", "竖图", "正方形"]),
            (self.widths, ["任意宽度", "宽度 ≥ 720", "宽度 ≥ 960", "宽度 ≥ 1920"]),
            (self.weight, ["任意大小", "小于 1 MB", "至少 1 MB"]),
        ]:
            box.addItems(options)
            left.addWidget(box)
            box.currentIndexChanged.connect(self.refresh)
        left.addStretch()
        label(left, "原图只读 · 本地索引", "hint")
        self.again = button(left, "重新扫描", lambda: self.load(self.root))
        center = column(main, "middle", 0, 21)
        top = QHBoxLayout()
        center.addLayout(top)
        self.title = label(top, "全部图片", "title")
        top.addStretch()
        self.openbtn = button(top, "＋  打开文件夹", self.choose, "primary")
        self.query = QLineEdit()
        self.query.setPlaceholderText("搜索文件名、子目录或标签     ·     支持多选导出")
        self.query.textChanged.connect(self.refresh)
        center.addWidget(self.query)
        self.status = label(center, "正在读取…", "hint")
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setSpacing(6)
        self.grid.setIconSize(QSize(184, 115))
        self.grid.currentItemChanged.connect(self.details)
        self.grid.itemDoubleClicked.connect(self.open_item)
        center.addWidget(self.grid, 1)
        self.bottom = label(center, "", "hint")
        right = column(main, "right", 274, 19)
        label(right, "图片详情", "title")
        self.hero = label(right, "")
        self.hero.setFixedSize(236, 151)
        self.hero.setAlignment(Qt.AlignCenter)
        self.name = label(right, "")
        self.meta = label(right, "", "hint")
        self.favorite = button(right, "☆  收藏", self.fav)
        self.favorite.setCheckable(True)
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("添加标签，按回车保存")
        self.tags.returnPressed.connect(self.persist)
        right.addWidget(self.tags)
        self.exif = button(right, "查看图片元数据", self.metadata)
        right.addSpacing(8)
        self.related = label(right, "", "hint")
        self.pairpic = label(right, "")
        self.pairpic.setFixedHeight(72)
        links = QHBoxLayout()
        right.addLayout(links)
        self.compare_button = button(links, "并排看", self.compare)
        self.jump = button(links, "查看关联图片", self.neighbor)
        right.addStretch()
        self.exportbtn = button(right, "导出所选副本", self.export, "primary")
        self.load(root)

    def choose(self):
        name = QFileDialog.getExistingDirectory(self, "打开图片文件夹", str(self.root))
        if name:
            self.load(Path(name))

    def load(self, root):
        self.openbtn.setEnabled(False)
        self.again.setEnabled(False)
        self.status.setText("正在读取…")
        self.worker = Worker(root, self.home)
        self.worker.tick.connect(lambda n: self.status.setText(f"扫描中 · {n} 张"))
        self.worker.finished.connect(self.loaded)
        self.worker.start()

    def closeEvent(self, event):
        if self.worker.isRunning():
            self.worker.requestInterruption()
            self.status.setText("扫描结束后关闭…")
            self.worker.finished.connect(self.close)
            event.ignore()
        else:
            super().closeEvent(event)

    def loaded(self):
        t = self.worker
        self.openbtn.setEnabled(True)
        self.again.setEnabled(True)
        if t.error:
            self.status.setText(t.error)
            if self.shot:
                print(t.error)
                QApplication.exit(1)
            return
        self.root = t.root
        self.rows = t.rows
        self.pairs = t.pairs
        self.index = {r["path"]: r for r in t.rows}
        self.fmt.blockSignals(True)
        self.fmt.clear()
        self.fmt.addItems(
            ["全部格式"] + sorted({Path(r["path"]).suffix[1:].upper() for r in t.rows})
        )
        self.fmt.blockSignals(False)
        for f in [self.shape, self.weight, self.widths]:
            f.setCurrentIndex(0)
        self.query.clear()
        self.bottom.setText(
            f"新建索引 {t.fresh} 张    ·    复用缓存 {len(t.rows) - t.fresh} 张    ·    跳过 {len(t.errors)} 项    /    双击查看原图"
        )
        self.bottom.setToolTip("\n".join(t.errors[:20]))
        self.switch(0)
        self.ready = True
        if self.shot:
            QTimer.singleShot(350, self.capture)

    def capture(self):
        if not self.grab().save(str(self.shot)):
            QApplication.exit(1)
            return
        print(self.status.text(), self.bottom.text())
        QApplication.quit()

    def switch(self, j):
        self.mode = j
        for i, b in enumerate(self.tabs):
            b.setChecked(i == j)
        self.refresh()

    def accepts(self, r):
        p = Path(r["path"])
        w, h = r["w"], r["h"]
        return (
            (
                not self.mode
                or (self.mode == 1 and r["path"] in self.pairs)
                or (self.mode == 2 and r["fav"])
            )
            and (
                not self.fmt.currentIndex()
                or p.suffix[1:].upper() == self.fmt.currentText()
            )
            and [True, w > h, w < h, w == h][self.shape.currentIndex()]
            and w >= [0, 720, 960, 1920][self.widths.currentIndex()]
            and [True, r["size"] < 1048576, r["size"] >= 1048576][
                self.weight.currentIndex()
            ]
            and self.query.text().casefold()
            in (str(p.relative_to(self.root)) + " " + r["tags"]).casefold()
        )

    def thumb(self, r):
        return str(self.home / (r["digest"] + ".jpg"))

    def refresh(self, *args):
        self.grid.clear()
        for b, name, n in zip(
            self.tabs,
            ["全部图片", "重复与相似", "我的收藏"],
            [len(self.rows), len(self.pairs), sum(r["fav"] for r in self.rows)],
        ):
            b.setText(f"{name}     {n}")
        self.title.setText(["全部图片", "重复与相似", "我的收藏"][self.mode])
        for r in self.rows:
            if not self.accepts(r):
                continue
            p = Path(r["path"])
            icon = QIcon(self.thumb(r))
            icon.addFile(self.thumb(r), QSize(), QIcon.Selected)
            item = QListWidgetItem(icon, ("★ " if r["fav"] else "") + p.name)
            item.setData(Qt.UserRole, r["path"])
            item.setSizeHint(QSize(193, 155))
            item.setToolTip(str(p))
            self.grid.addItem(item)
        self.status.setText(
            f"{self.root.name}     /     {self.grid.count()} 张图片     ·     {len(self.pairs)} 张有重复或相似项"
        )
        if self.grid.count():
            self.grid.setCurrentRow(0)
        else:
            self.details(None)

    def current(self):
        item = self.grid.currentItem()
        return self.index[item.data(Qt.UserRole)] if item else None

    def details(self, item, *args):
        for b in [self.favorite, self.tags, self.exif, self.exportbtn]:
            b.setEnabled(bool(item))
        for field in [
            self.hero,
            self.name,
            self.meta,
            self.tags,
            self.related,
            self.pairpic,
        ]:
            field.clear()
        self.jump.hide()
        self.compare_button.hide()
        if not item:
            self.name.setText("没有匹配的图片")
            return
        r = self.current()
        p = Path(r["path"])
        self.hero.setPixmap(
            QPixmap(self.thumb(r)).scaled(
                self.hero.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        self.name.setText(p.name)
        self.name.setToolTip(str(p))
        self.meta.setText(
            f"{r['w']} × {r['h']}     /     {p.suffix[1:].upper()}     /     {r['size'] / 1024:.1f} KB"
        )
        self.favorite.setChecked(bool(r["fav"]))
        self.favorite.setText("★  已收藏" if r["fav"] else "☆  收藏")
        self.tags.setText(r["tags"])
        near = self.pairs.get(str(p), {})
        if near:
            other = next(iter(near))
            self.related.setText(near[other] + "    /    " + Path(other).name)
            self.pairpic.setPixmap(
                QPixmap(self.thumb(self.index[other])).scaledToHeight(
                    72, Qt.SmoothTransformation
                )
            )
            self.jump.show()
            self.compare_button.show()

    def compare(self):
        current = self.current()
        if not current or not (pairs := self.pairs.get(current["path"])):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("并排看")
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.setModal(True)
        layout = QVBoxLayout(dialog)
        header = QHBoxLayout()
        layout.addLayout(header)
        relation = label(header, "", "title")
        header.addStretch()
        pick = QComboBox()
        for path in sorted(pairs, key=lambda p: (pairs[p] != "完全相同", p)):
            pick.addItem(str(Path(path).relative_to(self.root)), path)
        header.addWidget(pick)
        panels = QHBoxLayout()
        layout.addLayout(panels)
        area = self.screen().availableGeometry()
        frame = QSize(
            min(515, int(area.width() * 0.42)), min(340, int(area.height() * 0.57))
        )

        def panel():
            group = QVBoxLayout()
            panels.addLayout(group)
            preview = label(group, "")
            preview.setFixedSize(frame)
            preview.setAlignment(Qt.AlignCenter)
            filename = label(group, "")
            filename.setFixedWidth(frame.width())
            filename.setTextInteractionFlags(Qt.TextSelectableByMouse)
            details = label(group, "", "hint")

            def display(row):
                pixmap = QPixmap(self.thumb(row)).scaled(
                    frame, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                preview.setPixmap(pixmap)
                filename.setText(str(Path(row["path"]).relative_to(self.root)))
                details.setText(
                    f"{row['w']} × {row['h']}    ·    {row['size'] / 1024:.1f} KB"
                )

            return display

        panel()(current)
        set_right = panel()

        def update():
            chosen = pick.currentData()
            other = self.index[chosen]
            set_right(other)
            relation.setText(pairs[chosen])

        pick.currentIndexChanged.connect(update)
        update()
        label(layout, "这里看的是缩略图。关掉这个窗口，双击文件可以看原图。", "hint")
        self.comparison = dialog
        dialog.show()

    def neighbor(self):
        r = self.current()
        pairs = self.pairs.get(r["path"], {})
        if pairs:
            key = next(iter(pairs))
            self.switch(1)
            for box in [self.shape, self.fmt, self.widths, self.weight]:
                box.setCurrentIndex(0)
            self.query.clear()
            for i in range(self.grid.count()):
                if self.grid.item(i).data(Qt.UserRole) == key:
                    self.grid.setCurrentRow(i)
                    break

    def metadata(self):
        QMessageBox.information(
            self,
            "图片元数据",
            json.dumps(
                json.loads(self.current()["meta"]), ensure_ascii=False, indent=2
            ),
        )

    def persist(self):
        r = self.current()
        if not r:
            return
        r["tags"] = self.tags.text().strip()
        save_note(self.home, r["path"], r["fav"], r["tags"])
        self.bottom.setText("已保存到本地索引")

    def fav(self):
        r = self.current()
        r["fav"] = int(self.favorite.isChecked())
        self.persist()
        if self.mode == 2:
            self.refresh()
        else:
            self.grid.currentItem().setText(
                ("★ " if r["fav"] else "") + Path(r["path"]).name
            )
            self.favorite.setText("★  已收藏" if r["fav"] else "☆  收藏")
            self.tabs[2].setText(
                "我的收藏     " + str(sum(a["fav"] for a in self.rows))
            )

    def open_item(self, item):
        QDesktopServices.openUrl(QUrl.fromLocalFile(item.data(Qt.UserRole)))

    def export(self):
        items = self.grid.selectedItems()
        if not items:
            return
        dest = QFileDialog.getExistingDirectory(self, "导出副本，重名文件将跳过")
        if not dest:
            return
        count = 0
        for item in items:
            src = Path(item.data(Qt.UserRole))
            try:
                with src.open("rb") as a, (Path(dest) / src.name).open("xb") as b:
                    shutil.copyfileobj(a, b)
                count += 1
            except OSError:
                continue
        self.bottom.setText(f"导出 {count} 张，跳过 {len(items) - count} 张")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path, nargs="?", default=base / "examples")
    ap.add_argument("--cache", type=Path, default=base / ".cache")
    ap.add_argument("--shot", type=Path)
    o = ap.parse_args()
    if o.shot:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([])
    app.setStyle("Fusion")
    if o.shot:
        from PySide6.QtGui import QFontDatabase

        for family in ["msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "segoeuib.ttf"]:
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + family)
    window = Shelf(o.root.resolve(), o.cache.resolve(), o.shot)
    window.show()
    sys.exit(app.exec())
