from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np
from numpy.typing import ArrayLike, NDArray


class PageNotFoundError(ValueError):
    """The photo did not contain a detectable page boundary."""


@dataclass(frozen=True)
class Scan:
    rectified: NDArray[np.uint8]
    normalized: NDArray[np.uint8]
    image: NDArray[np.uint8]
    corners: NDArray[np.float32] | None


def _resize_for_analysis(gray: NDArray[np.uint8], long_side: int) -> NDArray[np.uint8]:
    height, width = gray.shape
    if max(height, width) <= long_side:
        return gray
    scale = long_side / max(height, width)
    size = (max(3, round(width * scale)), max(3, round(height * scale)))
    return cv2.resize(gray, size, interpolation=cv2.INTER_AREA)


def _detect_corners(gray: NDArray[np.uint8]) -> NDArray[np.float32]:
    small = _resize_for_analysis(gray, 1200)
    height, width = small.shape
    blurred = cv2.GaussianBlur(small, (5, 5), 0)
    edges = cv2.Canny(blurred, 30, 90)
    closed_edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    _, bright_regions = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)

    frame_area = (width - 1) * (height - 1)
    min_area = 0.18 * frame_area
    best_area = min_area
    best_quad = None
    for mask in (closed_edges, bright_regions):
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            if cv2.contourArea(contour) < min_area:
                continue
            perimeter = cv2.arcLength(contour, True)
            for tolerance in (0.02, 0.04):
                quad = cv2.approxPolyDP(contour, tolerance * perimeter, True)
                if len(quad) != 4 or not cv2.isContourConvex(quad):
                    continue
                area = cv2.contourArea(quad)
                # Exclude the camera frame when the bright region reaches every border.
                if best_area < area < 0.98 * frame_area:
                    best_area = area
                    best_quad = quad.reshape(4, 2)
                break

    if best_quad is None:
        raise PageNotFoundError("Batas halaman tidak terdeteksi.")

    if cv2.contourArea(best_quad, oriented=True) < 0:
        best_quad = best_quad[::-1]
    # Rotate the clockwise contour to start at the upper-left corner.
    first = np.lexsort((best_quad[:, 1], best_quad.sum(axis=1)))[0]
    ordered = np.roll(best_quad, -first, axis=0).astype(np.float32)
    original_height, original_width = gray.shape
    ordered[:, 0] *= (original_width - 1) / (width - 1)
    ordered[:, 1] *= (original_height - 1) / (height - 1)
    return ordered


def _validate_corners(corners: ArrayLike, image: NDArray[np.uint8]) -> NDArray[np.float32]:
    points = np.asarray(corners, dtype=np.float32)
    if points.shape != (4, 2) or not np.isfinite(points).all():
        raise ValueError("Masukkan empat pasang koordinat x,y.")
    height, width = image.shape[:2]
    if np.any(points < 0) or np.any(points > [width - 1, height - 1]):
        raise ValueError("Koordinat sudut harus berada di dalam foto.")
    if not cv2.isContourConvex(points) or cv2.contourArea(points, oriented=True) <= 1:
        raise ValueError("Urutkan sudut searah jarum jam mulai dari kiri atas.")
    return points


def _rectify(image: NDArray[np.uint8], points: NDArray[np.float32]) -> NDArray[np.uint8]:
    top_left, top_right, bottom_right, bottom_left = points
    top_width = np.linalg.norm(top_right - top_left)
    bottom_width = np.linalg.norm(bottom_right - bottom_left)
    left_height = np.linalg.norm(bottom_left - top_left)
    right_height = np.linalg.norm(bottom_right - top_right)
    width = round(max(top_width, bottom_width)) + 1
    height = round(max(left_height, right_height)) + 1
    if min(width, height) < 3:
        raise ValueError("Area halaman terlalu kecil untuk dipindai.")
    target = np.array(
        [(0, 0), (width - 1, 0), (width - 1, height - 1), (0, height - 1)],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(points, target)
    return cv2.warpPerspective(image, transform, (width, height), borderMode=cv2.BORDER_REPLICATE)


def _normalize_lighting(gray: NDArray[np.uint8]) -> NDArray[np.uint8]:
    small = _resize_for_analysis(gray, 512)
    size = max(5, (min(small.shape) // 12) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (size, size))
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)
    background = cv2.GaussianBlur(background, (0, 0), size / 6)
    background = cv2.resize(background, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
    return cv2.divide(gray, np.maximum(background, 1), scale=255)


def scan_document(
    image: NDArray[np.uint8],
    *,
    corners: ArrayLike | None = None,
    full_frame: bool = False,
    mode: str = "binary",
    block_size: int | None = None,
    offset: float = 10,
) -> Scan:
    """Deskew and normalize an RGB uint8 photo of a page."""
    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Gunakan foto RGB 8 bit.")
    if min(image.shape[:2]) < 3:
        raise ValueError("Lebar dan tinggi foto minimal 3 piksel.")
    if full_frame and corners is not None:
        raise ValueError("Pilih sudut manual atau seluruh foto.")
    if mode not in {"gray", "binary"}:
        raise ValueError("Pilih keluaran gray atau binary.")
    if block_size is not None and (block_size < 3 or block_size % 2 == 0):
        raise ValueError("Ukuran jendela ambang harus ganjil dan minimal 3.")
    if not isfinite(offset) or not 0 <= offset <= 255:
        raise ValueError("Offset ambang harus berada pada rentang 0–255.")

    points = None
    rectified = image
    if not full_frame:
        if corners is None:
            points = _detect_corners(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY))
        else:
            points = _validate_corners(corners, image)
        rectified = _rectify(image, points)

    gray = cv2.cvtColor(rectified, cv2.COLOR_RGB2GRAY)
    normalized = _normalize_lighting(gray)
    if mode == "gray":
        return Scan(rectified, normalized, normalized, points)

    short_side = min(normalized.shape)
    window = block_size if block_size is not None else max(15, (short_side // 24) | 1)
    window = min(window, short_side)
    window -= (window + 1) % 2
    binary = cv2.adaptiveThreshold(
        normalized, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, window, offset
    )
    return Scan(rectified, normalized, binary, points)
