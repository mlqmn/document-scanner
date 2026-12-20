from functools import partial
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGraphicsView, QHBoxLayout, QLabel, QMainWindow, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from .desktop_widgets import IMAGE_FILTER, ImageJob, ImageView, preview_panel, save_png_path
from .image_io import read_rgb, write_images
from .pipeline import PageNotFoundError, Scan, scan_document


STYLE = """
QMainWindow { background: #edf2f7; }
QLabel { color: #192c3e; font-size: 13px; }
QLabel#title { font-size: 27px; font-weight: 700; }
QLabel#sectionTitle { font-size: 14px; font-weight: 650; }
QLabel#muted { color: #495f73; }
QFrame#panel { background: #ffffff; border: 1px solid #cfdce7; border-radius: 12px; }
QPushButton, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #ffffff; color: #192c3e; border: 1px solid #aebfcd;
    border-radius: 6px; min-height: 25px; padding: 3px 9px; font-size: 13px;
}
QPushButton { font-weight: 600; }
QPushButton:hover { background: #e5eef7; }
QPushButton#primary { background: #24527a; color: white; border-color: #24527a; }
QPushButton#primary:hover { background: #1c4265; }
QPushButton:disabled, QPushButton#primary:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background: #eff3f6; color: #596b7c; border-color: #dbe4eb;
}
QPushButton:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: #2e6b9e; }
"""

CORNERS = ("kiri atas", "kanan atas", "kanan bawah", "kiri bawah")


class PageView(ImageView):
    corner_clicked = Signal(float, float)

    def __init__(self) -> None:
        super().__init__("Pilih foto dokumen")
        self.points: list[tuple[float, float]] = []
        self.selecting = False

    def set_corners(self, points: list[tuple[float, float]]) -> None:
        self.points = points
        self.viewport().update()

    def set_selecting(self, selecting: bool) -> None:
        if self.selecting == selecting:
            return
        self.selecting = selecting
        if selecting:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self.setToolTip("Klik sudut halaman. Gulir untuk memperbesar.")
        else:
            self.viewport().unsetCursor()
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            self.setToolTip("Gulir untuk memperbesar. Seret untuk menggeser.")

    def mousePressEvent(self, event) -> None:
        if self.selecting and event.button() == Qt.MouseButton.LeftButton:
            point = self.mapToScene(event.position().toPoint())
            bounds = self.picture.boundingRect()
            if bounds.contains(point):
                self.corner_clicked.emit(min(point.x(), bounds.width() - 1), min(point.y(), bounds.height() - 1))
            event.accept()
            return
        super().mousePressEvent(event)

    def drawForeground(self, painter, rect) -> None:
        super().drawForeground(painter, rect)
        if not self.points:
            return
        transform = painter.worldTransform()
        points = [transform.map(QPointF(x, y)) for x, y in self.points]
        outline = points + points[:1] if len(points) == 4 else points
        painter.save()
        painter.resetTransform()
        dark = QColor("#142839")
        blue = QColor("#79d5ff")
        painter.setPen(QPen(dark, 4))
        painter.drawPolyline(QPolygonF(outline))
        painter.setPen(QPen(blue, 2))
        painter.drawPolyline(QPolygonF(outline))
        for index, point in enumerate(points, 1):
            painter.setPen(QPen(dark, 1.5))
            painter.setBrush(blue)
            painter.drawEllipse(point, 9, 9)
            bounds = QRectF(point.x() - 9, point.y() - 9, 18, 18)
            painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, str(index))
        painter.restore()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Pemindaian Dokumen Kamera")
        self.resize(1140, 720)
        self.setMinimumSize(820, 530)
        self.setStyleSheet(STYLE)
        self.source: Path | None = None
        self.pixels: NDArray[np.uint8] | None = None
        self.result: Scan | None = None
        self.job: ImageJob | None = None
        self.closing = False

        self.original = PageView()
        self.original.corner_clicked.connect(self._add_corner)
        self.preview = ImageView("Hasil pemindaian akan tampil di sini")
        self.stage = QComboBox()
        self.stage.setAccessibleName("Tahap pratinjau")
        for label, value in (("Hasil akhir", "image"), ("Perspektif", "rectified"), ("Normalisasi", "normalized")):
            self.stage.addItem(label, value)
        self.stage.currentIndexChanged.connect(self._show_result)
        self.stage.setEnabled(False)

        self.open_button = QPushButton("Buka foto…")
        self.open_button.setObjectName("primary")
        self.open_button.setShortcut(QKeySequence(QKeySequence.StandardKey.Open))
        self.open_button.clicked.connect(self._open_photo)
        self.save_button = QPushButton("Simpan PNG…")
        self.save_button.setShortcut(QKeySequence(QKeySequence.StandardKey.Save))
        self.save_button.setToolTip("Simpan tahap yang sedang ditampilkan dalam resolusi penuh")
        self.save_button.clicked.connect(self._save_photo)
        self.save_button.setEnabled(False)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 14, 20, 12)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("Pemindaian Dokumen Kamera")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.open_button)
        header.addWidget(self.save_button)
        layout.addLayout(header)

        workspace = QHBoxLayout()
        workspace.setSpacing(12)
        self.settings = self._settings_panel()
        workspace.addWidget(self.settings)
        workspace.addWidget(preview_panel(self.original, "Foto asli"), 1)
        workspace.addWidget(preview_panel(self.preview, self.stage), 1)
        layout.addLayout(workspace, 1)
        self.status = QLabel("Buka foto untuk mulai.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.setCentralWidget(root)
        self._refresh_controls()

    def _settings_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(238)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        heading = QLabel("Pengaturan")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)

        self.region = QComboBox()
        self.region.addItem("Deteksi otomatis", "auto")
        self.region.addItem("Pilih empat sudut", "manual")
        self.region.addItem("Seluruh foto", "full")
        self.mode = QComboBox()
        self.mode.addItem("Hitam-putih", "binary")
        self.mode.addItem("Grayscale", "gray")
        for text, control in (("Area halaman", self.region), ("Keluaran", self.mode)):
            field = QVBoxLayout()
            field.setSpacing(4)
            label = QLabel(text)
            label.setBuddy(control)
            field.addWidget(label)
            field.addWidget(control)
            layout.addLayout(field)

        self.block_size = QSpinBox()
        self.block_size.setRange(1, 255)
        self.block_size.setSingleStep(2)
        self.block_size.setSpecialValueText("Otomatis")
        self.block_size.setToolTip("Ukuran ganjil untuk jendela ambang lokal")
        self.offset = QDoubleSpinBox()
        self.offset.setRange(0, 255)
        self.offset.setDecimals(1)
        self.offset.setValue(10)
        self.offset.setToolTip("Konstanta pengurang pada ambang lokal")

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.addRow("Jendela ambang", self.block_size)
        form.addRow("Offset ambang", self.offset)
        layout.addLayout(form)
        self.undo = QPushButton("Urungkan sudut")
        self.undo.clicked.connect(self._undo_corner)
        layout.addWidget(self.undo)
        self.apply = QPushButton("Pindai halaman")
        self.apply.setObjectName("primary")
        self.apply.clicked.connect(self._process)
        layout.addWidget(self.apply)
        layout.addStretch(1)
        self.source_label = QLabel()
        self.source_label.setObjectName("muted")
        self.source_label.setTextFormat(Qt.TextFormat.PlainText)
        self.source_label.setWordWrap(True)
        layout.addWidget(self.source_label)

        self.region.currentIndexChanged.connect(self._region_changed)
        self.mode.currentIndexChanged.connect(self._pending)
        self.block_size.valueChanged.connect(self._pending)
        self.offset.valueChanged.connect(self._pending)
        return panel

    def _open_photo(self) -> None:
        directory = str(self.source.parent) if self.source is not None else ""
        name, _ = QFileDialog.getOpenFileName(self, "Buka foto dokumen", directory, IMAGE_FILTER)
        if not name:
            return
        source = Path(name)
        try:
            pixels = read_rgb(source)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self._set_status(str(error), error=True)
            return
        self.source = source
        self.pixels = pixels
        self.result = None
        height, width = pixels.shape[:2]
        self.source_label.setText(f"{source.name}\n{width} × {height} piksel")
        self.original.set_corners([])
        self.original.set_image(pixels)
        self.preview.set_image(None)
        self.stage.setCurrentIndex(0)
        if self.region.currentData() == "manual":
            self.stage.setEnabled(False)
            self._pending()
        else:
            self._process()

    def _region_changed(self) -> None:
        self.original.set_corners([])
        self._pending()

    def _add_corner(self, x: float, y: float) -> None:
        self.original.set_corners([*self.original.points, (x, y)])
        self._pending()

    def _undo_corner(self) -> None:
        self.original.set_corners(self.original.points[:-1])
        self._pending()

    def _pending(self) -> None:
        self.save_button.setEnabled(False)
        self._refresh_controls()
        count = len(self.original.points)
        if self.region.currentData() == "manual" and count < 4:
            self._set_status(f"Sudut {count + 1} dari 4 · Klik sudut {CORNERS[count]} halaman pada foto asli.")
        else:
            self._set_status("Pilih Pindai halaman untuk memperbarui hasil.")

    def _refresh_controls(self) -> None:
        ready = self.pixels is not None and self.job is None
        manual = self.region.currentData() == "manual"
        binary = self.mode.currentData() == "binary"
        count = len(self.original.points)
        self.open_button.setEnabled(self.job is None)
        self.settings.setEnabled(ready)
        self.block_size.setEnabled(binary)
        self.offset.setEnabled(binary)
        self.undo.setVisible(manual)
        self.undo.setEnabled(count > 0)
        self.apply.setEnabled(not manual or count == 4)
        self.original.set_selecting(ready and manual and count < 4)

    def _process(self) -> None:
        if self.pixels is None or self.job is not None:
            return
        region = self.region.currentData()
        mode = self.mode.currentData()
        window_size = self.block_size.value()
        work = partial(
            scan_document,
            self.pixels,
            corners=tuple(self.original.points) if region == "manual" else None,
            full_frame=region == "full",
            mode=mode,
            block_size=window_size if mode == "binary" and window_size > 1 else None,
            offset=self.offset.value(),
        )
        self.result = None
        self.save_button.setEnabled(False)
        self.stage.setEnabled(False)
        self._set_status("Memindai halaman…")
        self.job = ImageJob(work, self)
        self.job.finished.connect(self._finish)
        self._refresh_controls()
        self.job.start()

    def _finish(self) -> None:
        job = self.job
        self.job = None
        self.result = job.result
        problem = job.error
        job.deleteLater()
        if self.closing:
            self.close()
            return
        if self.result is not None and self.result.corners is not None:
            self.original.set_corners([(float(x), float(y)) for x, y in self.result.corners])
        self._refresh_controls()
        self.stage.setEnabled(self.result is not None)
        self.save_button.setEnabled(self.result is not None)
        self._show_result()
        if isinstance(problem, PageNotFoundError):
            self.original.set_corners([])
            self._set_status("Batas halaman tidak terdeteksi. Pilih empat sudut atau gunakan seluruh foto.", error=True)
        elif problem is not None:
            self._set_status(str(problem), error=True)

    def _show_result(self) -> None:
        if self.result is None:
            self.preview.set_image(None)
            return
        pixels = getattr(self.result, self.stage.currentData())
        self.preview.set_image(pixels, keep_view=True)
        if self.save_button.isEnabled():
            height, width = pixels.shape[:2]
            self._set_status(f"{self.stage.currentText()} · {width} × {height} piksel")

    def _save_photo(self) -> None:
        if self.source is None or self.result is None or not self.save_button.isEnabled():
            return
        stage = self.stage.currentData()
        suffix = {"image": "pindai", "rectified": "perspektif", "normalized": "normalisasi"}[stage]
        try:
            path = save_png_path(self, self.source.with_name(f"{self.source.stem}-{suffix}.png"))
            if path is None:
                return
            write_images(self.source, [(path, getattr(self.result, stage))])
        except (OSError, ValueError) as error:
            self._set_status(str(error), error=True)
            return
        self._set_status(f"Tersimpan di {path}")

    def _set_status(self, text: str, *, error: bool = False) -> None:
        self.status.setStyleSheet("color: #a12a29;" if error else "color: #495f73;")
        self.status.setText(text)

    def closeEvent(self, event) -> None:
        if self.job is not None:
            self.closing = True
            self._set_status("Menutup setelah pemindaian selesai…")
            event.ignore()
            return
        super().closeEvent(event)


def main() -> int:
    app = QApplication([])
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()
