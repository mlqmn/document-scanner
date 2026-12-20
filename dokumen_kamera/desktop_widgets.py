from collections.abc import Callable
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFrame, QGraphicsScene, QGraphicsView,
    QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from .pipeline import Scan


IMAGE_FILTER = "Foto (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;Semua berkas (*)"


class ImageView(QGraphicsView):
    def __init__(self, empty_text: str) -> None:
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.picture = self.scene().addPixmap(QPixmap())
        self.picture.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.empty_text = empty_text
        self.fit_scale = 1.0
        self.fitted = True
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(215, 240)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setBackgroundBrush(QColor("#20252b"))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setToolTip("Gulir untuk memperbesar. Seret untuk menggeser.")

    def set_image(self, pixels: NDArray[np.uint8] | None, *, keep_view: bool = False) -> None:
        pixmap = QPixmap()
        if pixels is not None:
            height, width = pixels.shape[:2]
            contiguous = np.ascontiguousarray(pixels)
            pixel_format = QImage.Format.Format_RGB888 if pixels.ndim == 3 else QImage.Format.Format_Grayscale8
            image = QImage(contiguous.data, width, height, contiguous.strides[0], pixel_format)
            pixmap = QPixmap.fromImage(image.copy())
        same_size = pixmap.size() == self.picture.pixmap().size()
        self.picture.setPixmap(pixmap)
        self.setSceneRect(self.picture.boundingRect())
        if not (keep_view and same_size):
            self.fit_image()
        self.viewport().update()

    def fit_image(self) -> None:
        self.resetTransform()
        if not self.picture.pixmap().isNull():
            self.fitInView(self.picture, Qt.AspectRatioMode.KeepAspectRatio)
        self.fit_scale = self.transform().m11()
        self.fitted = True

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.fitted:
            self.fit_image()

    def wheelEvent(self, event) -> None:
        steps = event.angleDelta().y() / 120
        if not steps or self.picture.pixmap().isNull():
            super().wheelEvent(event)
            return
        scale = self.transform().m11()
        target = scale * 1.2 ** steps
        if target <= self.fit_scale:
            self.fit_image()
        else:
            multiplier = min(target, max(8.0, self.fit_scale * 6)) / scale
            self.scale(multiplier, multiplier)
            self.fitted = False
        event.accept()

    def drawForeground(self, painter, rect) -> None:
        if self.picture.pixmap().isNull():
            painter.save()
            painter.resetTransform()
            painter.setPen(QColor("#ccd2d8"))
            painter.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            painter.restore()


class ImageJob(QThread):
    def __init__(self, work: Callable[[], Scan], parent: QWidget) -> None:
        super().__init__(parent)
        self.work = work
        self.result: Scan | None = None
        self.error: Exception | None = None

    def run(self) -> None:
        try:
            self.result = self.work()
        except Exception as error:
            self.error = error


def preview_panel(view: ImageView, caption: str | QComboBox) -> QFrame:
    panel = QFrame()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(10, 10, 10, 10)

    header = QHBoxLayout()
    if isinstance(caption, str):
        label = QLabel(caption)
        label.setObjectName("sectionTitle")
        header.addWidget(label)
    else:
        header.addWidget(caption)
    header.addStretch(1)
    fit = QPushButton("Pas")
    fit.setAccessibleName("Pas ke panel")
    fit.setToolTip("Pas ke ukuran panel")
    fit.clicked.connect(view.fit_image)
    header.addWidget(fit)
    layout.addLayout(header)
    layout.addWidget(view, 1)
    return panel


def save_png_path(parent: QWidget, suggested: Path) -> Path | None:
    dialog = QFileDialog(parent, "Simpan citra PNG", str(suggested.parent), "PNG (*.png)")
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    dialog.setDefaultSuffix("png")
    dialog.selectFile(suggested.name)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    path = Path(dialog.selectedFiles()[0])
    if path.suffix.lower() != ".png":
        raise ValueError("Gunakan ekstensi .png untuk menyimpan citra.")
    return path
