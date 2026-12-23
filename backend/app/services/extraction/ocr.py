"""Page rendering and OCR.

Recognition is PaddleOCR's detection/recognition models run through ONNX Runtime *inside this process*
(package: rapidocr-onnxruntime). No page image ever leaves the host, which is what makes the
data-residency claim checkable: residency of inference == residency of the server.
"""
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from ...core.config import get_settings

DPI = 150
_local = threading.local()


@dataclass
class Line:
    text: str
    conf: float
    box: list[float]    # x0,y0,x1,y1 in 0..1 of the rendered page: used for source highlighting
    # de-skewed centre-line geometry in pixels: used for pairing labels with values
    x: float
    y: float
    h: float


@dataclass
class PageOCR:
    page: int
    width: int
    height: int
    skew: float
    lines: list[Line]
    doc_type: str | None = None  # filled in once the page has been classified

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        return PageOCR(**{**d, "lines": [Line(**ln) for ln in d["lines"]]})


def render_pages(path: Path, max_pages: int | None = None) -> list[np.ndarray]:
    """BGR page images. PDFs are rasterised at 150 dpi, photos are used as they are."""
    if path.suffix.lower() == ".pdf":
        out = []
        with pymupdf.open(path) as doc:
            for i, pg in enumerate(doc):
                if max_pages and i >= max_pages:
                    break
                px = pg.get_pixmap(dpi=DPI, colorspace=pymupdf.csRGB)
                img = np.frombuffer(px.samples, np.uint8).reshape(px.h, px.w, 3)
                out.append(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        return out
    img = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)  # honours EXIF rotation
    if img is None:
        raise ValueError("image cannot be decoded")
    side = max(img.shape[:2])
    if side > 2600:
        k = 2600 / side
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return [img]


def content_box(img: np.ndarray) -> tuple[int, int, int, int]:
    """Bounding box of the ink, ignoring speckle and the table a photo was taken on. Falls back to the full page."""
    H, W = img.shape[:2]
    gray = cv2.medianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 5)
    n, _, st, _ = cv2.connectedComponentsWithStats((gray > 190).astype(np.uint8), connectivity=8)
    if n < 2:
        return 0, 0, W, H
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    px, py, pw, ph = (int(v) for v in st[k, :4])
    if pw * ph < 0.3 * W * H:
        return 0, 0, W, H
    ink = (gray < 130).astype(np.uint8)
    m = 6
    ink[: py + m] = 0
    ink[py + ph - m:] = 0
    ink[:, : px + m] = 0
    ink[:, px + pw - m:] = 0
    ink = cv2.dilate(ink, np.ones((5, 15), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = [s for s in st[1:] if s[cv2.CC_STAT_AREA] > 260]
    if not keep:
        return 0, 0, W, H
    x0 = min(s[0] for s in keep); y0 = min(s[1] for s in keep)
    x1 = max(s[0] + s[2] for s in keep); y1 = max(s[1] + s[3] for s in keep)
    p = 40
    # a dark title band touching the page edge (member cards) is above the ink box, so keep the page top
    y0 = py if y0 - py < 260 else y0
    return max(0, int(x0) - p), max(0, int(y0) - p), min(W, int(x1) + p), min(H, int(y1) + p)


def _engine():
    if not hasattr(_local, "engine"):
        from rapidocr_onnxruntime import RapidOCR
        _local.engine = RapidOCR(intra_op_num_threads=get_settings().ocr_threads, inter_op_num_threads=1)
    return _local.engine


def ocr_page(img: np.ndarray, page: int) -> PageOCR:
    H, W = img.shape[:2]
    x0, y0, x1, y1 = content_box(img)
    raw, _ = _engine()(img[y0:y1, x0:x1], use_cls=False)
    quads = [(np.array(b, float) + [x0, y0], t.strip(), float(s)) for b, t, s in (raw or []) if t.strip()]
    # skew = median slope of the long text lines, weighted towards the longest
    slopes = [np.arctan2(q[1][1] - q[0][1], q[1][0] - q[0][0]) for q, _, _ in quads if q[1][0] - q[0][0] > 110]
    skew = float(np.median(slopes)) if slopes else 0.0
    c, s = np.cos(-skew), np.sin(-skew)
    lines = []
    for q, t, conf in quads:
        left = (q[0] + q[3]) / 2
        lines.append(Line(
            text=t, conf=round(conf, 4),
            box=[round(float(v), 4) for v in (q[:, 0].min() / W, q[:, 1].min() / H, q[:, 0].max() / W, q[:, 1].max() / H)],
            x=round(float(left[0] * c - left[1] * s), 1), y=round(float(left[0] * s + left[1] * c), 1),
            h=round(float(np.linalg.norm(q[3] - q[0])), 1)))
    lines.sort(key=lambda ln: (ln.y, ln.x))
    return PageOCR(page, W, H, round(np.degrees(skew), 2), lines)


def ocr_file(path: Path, max_pages: int | None = None) -> list[PageOCR]:
    return [ocr_page(img, i) for i, img in enumerate(render_pages(path, max_pages), 1)]
