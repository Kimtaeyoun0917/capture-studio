import os
import subprocess
import sys
import tempfile
from typing import Any, List, Optional, Tuple
from PyQt5.QtCore import QRect
from PyQt5.QtGui import QImage

CREATE_NO_WINDOW = 0x08000000
_U2NETP_NET: Any = None
_U2NETP_TRIED: bool = False
_ESRGAN_NET: Any = None
_ESRGAN_TRIED: bool = False


def release_ai_models() -> None:
    """Drop cached OpenCV DNN sessions (u2netp saliency + Real-ESRGAN) so their native memory is not held
    while the app idles in the tray. They are re-loaded transparently on the next AI action."""
    global _U2NETP_NET, _U2NETP_TRIED, _ESRGAN_NET, _ESRGAN_TRIED
    _U2NETP_NET = None
    _U2NETP_TRIED = False
    _ESRGAN_NET = None
    _ESRGAN_TRIED = False


def _get_u2netp_model_path() -> Optional[str]:
    bases = []
    if hasattr(sys, "_MEIPASS"):
        bases.append(getattr(sys, "_MEIPASS"))
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    for b in bases:
        cand = os.path.join(b, "models", "u2netp.onnx")
        if os.path.isfile(cand):
            return cand
    return None


def find_face_cascade_path() -> Optional[str]:
    """Locate haarcascade_frontalface_default.xml: bundled models folder first (OpenCV 5 wheels no longer ship cv2/data),
    then the classic cv2.data.haarcascades location for older OpenCV 4 installs."""
    bases = []
    if hasattr(sys, "_MEIPASS"):
        bases.append(getattr(sys, "_MEIPASS"))
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    for b in bases:
        cand = os.path.join(b, "models", "haarcascade_frontalface_default.xml")
        if os.path.isfile(cand):
            return cand
    try:
        import cv2

        cand = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        if os.path.isfile(cand):
            return cand
    except Exception:
        pass
    return None


def _get_u2netp_net():
    """Lazy-load bundled u2netp.onnx (~4.5MB) on CPU via OpenCV DNN (100% offline)."""
    global _U2NETP_NET, _U2NETP_TRIED
    if _U2NETP_NET is not None:
        return _U2NETP_NET
    if _U2NETP_TRIED:
        return None
    _U2NETP_TRIED = True
    try:
        import cv2

        path = _get_u2netp_model_path()
        if path:
            _U2NETP_NET = cv2.dnn.readNetFromONNX(path)
    except Exception:
        _U2NETP_NET = None
    return _U2NETP_NET


def predict_ai_saliency(bgr) -> Optional[Any]:
    """Return float32 (H, W) foreground probability map in [0, 1] using local u2netp ONNX."""
    net = _get_u2netp_net()
    if net is None:
        return None
    try:
        import cv2
        import numpy as np

        h, w = bgr.shape[:2]
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        inp = cv2.resize(rgb, (320, 320), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        inp = (inp - mean) / std
        blob = inp.transpose(2, 0, 1)[None, ...]
        net.setInput(blob)
        out = net.forward()
        pred = out[0, 0]
        lo, hi = float(pred.min()), float(pred.max())
        if hi - lo < 1e-6:
            return np.zeros((h, w), dtype=np.float32)
        pred = (pred - lo) / (hi - lo)
        return cv2.resize(pred.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    except Exception:
        return None


def _qimage_to_rgba_array(qimage: QImage):
    import numpy as np

    rgba = qimage.convertToFormat(QImage.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    ptr = rgba.bits()
    ptr.setsize(rgba.byteCount())
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()
    return arr, w, h


def _rgba_array_to_qimage(arr) -> QImage:
    h, w = arr.shape[:2]
    out_img = QImage(arr.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
    return out_img.convertToFormat(QImage.Format_ARGB32)


def find_tesseract() -> str:
    candidates = [
        "tesseract",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for c in candidates:
        try:
            res = subprocess.run([c, "--version"], capture_output=True, text=True, timeout=3, creationflags=CREATE_NO_WINDOW)
            if res.returncode == 0:
                return c
        except Exception:
            pass
    return ""


def run_ocr(image_path: str, lang: str = "kor+eng") -> Tuple[bool, str]:
    """
    Run offline OCR via Tesseract 5 if installed, else Windows 10/11 built-in WinRT OCR.
    Writes output to a UTF-8 file to avoid Windows CP949/OEM console encoding corruption (한글 깨짐 방지).
    """
    tess = find_tesseract()
    if tess:
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as out_tf:
            out_base = out_tf.name[:-4]
            out_txt = out_tf.name
        try:
            res = subprocess.run(
                [tess, image_path, out_base, "-l", lang],
                capture_output=True,
                timeout=15,
                creationflags=CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and os.path.exists(out_txt):
                with open(out_txt, "r", encoding="utf-8", errors="replace") as f:
                    txt = f.read().strip()
                return True, txt if txt else "(인식된 텍스트가 없습니다)"
        except Exception as e:
            return False, f"Tesseract 실행 오류: {e}"
        finally:
            if os.path.exists(out_txt):
                try:
                    os.remove(out_txt)
                except Exception:
                    pass

    # Fallback: Windows 10/11 built-in Windows.Media.Ocr writing UTF-8 directly to a temp file
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as out_tf:
        out_txt = out_tf.name
    with tempfile.NamedTemporaryFile(suffix=".ps1", delete=False, mode="w", encoding="utf-8-sig") as ps_tf:
        ps_path = ps_tf.name
        esc_img = image_path.replace("'", "''")
        esc_out = out_txt.replace("'", "''")
        ps_tf.write(
            f"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
function Await($WinRtTask, $ResultType) {{
    $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{esc_img}')) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language('ko-KR')))
if ($null -eq $engine) {{ $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }}
if ($null -eq $engine) {{ $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language('en-US'))) }}
$res = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$lines = @()
foreach ($ln in $res.Lines) {{ $lines += $ln.Text }}
$joined = $lines -join "`r`n"
[System.IO.File]::WriteAllText('{esc_out}', $joined, [System.Text.UTF8Encoding]::new($false))
"""
        )

    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_path],
            capture_output=True,
            timeout=25,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and os.path.exists(out_txt):
            with open(out_txt, "r", encoding="utf-8", errors="replace") as f:
                text = f.read().strip()
            return True, text if text else "(인식된 텍스트가 없습니다)"
        return False, "OCR 엔진(Tesseract 5 또는 Windows OCR)을 사용할 수 없습니다."
    except Exception as e:
        return False, f"OCR 실행 실패: {e}"
    finally:
        for p in (out_txt, ps_path):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def detect_faces_local(qimage_path: str) -> List[Tuple[int, int, int, int]]:
    """Local CPU face detection using OpenCV Haar Cascade (no external network)."""
    try:
        import cv2
        import numpy as np

        data = np.fromfile(qimage_path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            return []
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cascade_path = find_face_cascade_path()
        if not cascade_path:
            return []
        face_cascade = cv2.CascadeClassifier(cascade_path)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(24, 24))
        return [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]
    except Exception:
        return []


def remove_background_snuggi(qimage: QImage, roi: Optional[QRect] = None, keep_largest_only: bool = False) -> Tuple[bool, QImage, str]:
    """
    Offline AI + Edge-Aware subject/person cutout ('스누끼' / 누끼):
    - Uses bundled local u2netp ONNX AI model (via cv2.dnn, 100% offline) combined with
      edge-aware refinement for crisp hair/person/object silhouettes.
    - If `roi` is specified, runs high-resolution cropped AI segmentation + GrabCut inside `roi`.
    """
    try:
        import cv2
        import numpy as np

        arr, w, h = _qimage_to_rgba_array(qimage)
        if w < 10 or h < 10:
            return False, qimage, "이미지가 너무 작습니다."
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)

        # 1. Full-image 1-click AI auto background removal
        if roi is None:
            prob = predict_ai_saliency(bgr)
            if prob is not None and int(np.count_nonzero(prob >= 0.45)) >= 25:
                soft = np.clip((prob - 0.14) / 0.72, 0.0, 1.0)
                alpha = (soft * 255.0).astype(np.uint8)
                alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
                out_arr = arr.copy()
                out_arr[:, :, 3] = np.minimum(arr[:, :, 3], alpha)
                return True, _rgba_array_to_qimage(out_arr), "AI 자동 배경 제거(누끼)가 완료되었습니다."

        has_roi = False
        if roi is not None:
            r = roi.normalized().intersected(QRect(1, 1, w - 2, h - 2))
            if r.width() >= 10 and r.height() >= 10:
                rect = (r.x(), r.y(), r.width(), r.height())
                has_roi = True
            else:
                rect = (max(1, int(w * 0.05)), max(1, int(h * 0.05)), max(2, int(w * 0.9)), max(2, int(h * 0.9)))
        else:
            margin_x = max(2, int(w * 0.05))
            margin_y = max(2, int(h * 0.05))
            rect = (margin_x, margin_y, max(2, w - margin_x * 2), max(2, h - margin_y * 2))

        # 2. High-res cropped AI segmentation inside ROI when ROI is given
        if has_roi:
            rx, ry, rw, rh = rect
            pad_x = max(12, int(rw * 0.14))
            pad_y = max(12, int(rh * 0.14))
            x0, y0 = max(0, rx - pad_x), max(0, ry - pad_y)
            x1, y1 = min(w, rx + rw + pad_x), min(h, ry + rh + pad_y)
            crop_bgr = bgr[y0:y1, x0:x1]
            crop_prob = predict_ai_saliency(crop_bgr)
            if crop_prob is not None:
                full_prob = np.zeros((h, w), dtype=np.float32)
                full_prob[y0:y1, x0:x1] = crop_prob
                roi_gate = np.zeros((h, w), dtype=np.uint8)
                roi_gate[ry : ry + rh, rx : rx + rw] = 255
                in_roi_fg = int(np.count_nonzero((full_prob >= 0.45) & (roi_gate > 0)))
                if in_roi_fg >= 30:
                    soft = np.clip((full_prob - 0.14) / 0.72, 0.0, 1.0)
                    alpha = (soft * 255.0).astype(np.uint8)
                    alpha = cv2.bitwise_and(alpha, roi_gate)
                    if keep_largest_only:
                        bin_m = (alpha >= 80).astype(np.uint8) * 255
                        num_l, labels, stats, _ = cv2.connectedComponentsWithStats(bin_m, connectivity=8)
                        if num_l > 1:
                            max_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                            keep = cv2.dilate((labels == max_lbl).astype(np.uint8) * 255, np.ones((7, 7), np.uint8))
                            alpha = cv2.bitwise_and(alpha, keep)
                    alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
                    out_arr = arr.copy()
                    out_arr[:, :, 3] = np.minimum(arr[:, :, 3], alpha)
                    return True, _rgba_array_to_qimage(out_arr), "선택한 인물/물건 AI 누끼가 완료되었습니다."

        max_side = 1100
        scale = min(1.0, max_side / float(max(w, h)))
        if scale < 1.0:
            sw, sh = max(10, int(w * scale)), max(10, int(h * scale))
            work_bgr = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA)
            s_rect = (
                max(1, int(rect[0] * scale)),
                max(1, int(rect[1] * scale)),
                max(2, min(sw - 2, int(rect[2] * scale))),
                max(2, min(sh - 2, int(rect[3] * scale))),
            )
        else:
            sw, sh = w, h
            work_bgr = bgr
            s_rect = rect

        smooth_bgr = cv2.bilateralFilter(work_bgr, d=5, sigmaColor=35, sigmaSpace=35)
        mask = np.zeros((sh, sw), np.uint8)
        bgd_model = np.zeros((1, 65), np.float64)
        fgd_model = np.zeros((1, 65), np.float64)
        cv2.grabCut(smooth_bgr, mask, s_rect, bgd_model, fgd_model, 7, cv2.GC_INIT_WITH_RECT)

        fg_mask = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        if has_roi:
            rx, ry, rw, rh = s_rect
            roi_gate = np.zeros_like(fg_mask)
            roi_gate[ry : ry + rh, rx : rx + rw] = 255
            fg_mask = cv2.bitwise_and(fg_mask, roi_gate)

        k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, k3, iterations=2)
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, k3, iterations=1)

        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_mask, connectivity=8)
        if num_labels > 1:
            areas = stats[1:, cv2.CC_STAT_AREA]
            max_area = int(areas.max())
            cleaned = np.zeros_like(fg_mask)
            for lbl in range(1, num_labels):
                area = int(stats[lbl, cv2.CC_STAT_AREA])
                if keep_largest_only:
                    if area == max_area:
                        cleaned[labels == lbl] = 255
                else:
                    if area >= max(100, int(max_area * 0.03)):
                        cleaned[labels == lbl] = 255
            fg_mask = cleaned

        if scale < 1.0:
            fg_mask = cv2.resize(fg_mask, (w, h), interpolation=cv2.INTER_LINEAR)

        alpha = cv2.GaussianBlur(fg_mask, (3, 3), 0)
        final_alpha = np.minimum(arr[:, :, 3], alpha)
        if int(np.count_nonzero(final_alpha)) == 0:
            return False, qimage, "선택 영역에서 인물/물건을 분리하지 못했습니다. 대상 주위를 조금 더 여유 있게 드래그해 주세요."

        out_arr = arr.copy()
        out_arr[:, :, 3] = final_alpha
        label = "선택한 인물/물건 누끼가 완료되었습니다." if has_roi else "배경 제거(누끼)가 완료되었습니다."
        return True, _rgba_array_to_qimage(out_arr), label
    except Exception as e:
        return False, qimage, f"누끼 처리 오류: {e}"


def remove_color_background(qimage: QImage, seed_x: int, seed_y: int, tolerance: int = 32) -> Tuple[bool, QImage, str]:
    """Flood-fill contiguous background color from clicked point to transparent (magic eraser)."""
    try:
        import cv2
        import numpy as np

        rgba = qimage.convertToFormat(QImage.Format_RGBA8888)
        w, h = rgba.width(), rgba.height()
        if not (0 <= seed_x < w and 0 <= seed_y < h):
            return False, qimage, "유효한 위치가 아닙니다."

        ptr = rgba.bits()
        ptr.setsize(rgba.byteCount())
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)

        ff_mask = np.zeros((h + 2, w + 2), np.uint8)
        lo = (tolerance, tolerance, tolerance)
        up = (tolerance, tolerance, tolerance)
        cv2.floodFill(bgr, ff_mask, (seed_x, seed_y), (0, 0, 0), lo, up, flags=4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))

        bg_region = ff_mask[1:-1, 1:-1]
        bg_soft = cv2.GaussianBlur(bg_region, (3, 3), 0)
        keep_alpha = 255 - bg_soft
        arr[:, :, 3] = np.minimum(arr[:, :, 3], keep_alpha)

        out_img = QImage(arr.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
        return True, out_img.convertToFormat(QImage.Format_ARGB32), "선택한 배경색을 투명하게 제거했습니다."
    except Exception as e:
        return False, qimage, f"배경색 제거 오류: {e}"


def remove_background_freeform_polygon(qimage: QImage, points: List[Tuple[float, float]]) -> Tuple[bool, QImage, str]:
    """
    Freeform lasso cutout ('자유형 누끼'):
    Uses user's traced polygon to initialize GrabCut with GC_INIT_WITH_MASK
    (outside polygon = definite BG, inside = probable FG, eroded core = definite FG).
    """
    try:
        import cv2
        import numpy as np

        if len(points) < 3:
            return False, qimage, "자유형 영역을 3점 이상 그려 주세요."

        rgba = qimage.convertToFormat(QImage.Format_RGBA8888)
        w, h = rgba.width(), rgba.height()
        ptr = rgba.bits()
        ptr.setsize(rgba.byteCount())
        arr = np.frombuffer(ptr, dtype=np.uint8).reshape((h, w, 4)).copy()
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)

        max_side = 1100
        scale = min(1.0, max_side / float(max(w, h)))
        sw = max(10, int(w * scale))
        sh = max(10, int(h * scale))
        work_bgr = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA) if scale < 1.0 else bgr

        poly = np.array([[int(round(px * scale)), int(round(py * scale))] for px, py in points], dtype=np.int32)
        poly_mask = np.zeros((sh, sw), np.uint8)
        cv2.fillPoly(poly_mask, [poly], 255)

        if int(np.count_nonzero(poly_mask)) < 25:
            return False, qimage, "선택한 자유형 영역이 너무 작습니다."

        # Build GrabCut mask: outside=GC_BGD, inside=GC_PR_FGD, eroded core=GC_FGD
        gc_mask = np.full((sh, sw), cv2.GC_BGD, np.uint8)
        gc_mask[poly_mask == 255] = cv2.GC_PR_FGD

        erode_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
        core = cv2.erode(poly_mask, erode_k, iterations=1)
        if int(np.count_nonzero(core)) >= 15:
            gc_mask[core == 255] = cv2.GC_FGD

        try:
            smooth_bgr = cv2.bilateralFilter(work_bgr, d=5, sigmaColor=35, sigmaSpace=35)
            bgd_model = np.zeros((1, 65), np.float64)
            fgd_model = np.zeros((1, 65), np.float64)
            cv2.grabCut(smooth_bgr, gc_mask, None, bgd_model, fgd_model, 6, cv2.GC_INIT_WITH_MASK)
            fg_mask = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
            fg_mask = cv2.bitwise_and(fg_mask, poly_mask)
            if int(np.count_nonzero(fg_mask)) < 15:
                fg_mask = poly_mask
        except Exception:
            fg_mask = poly_mask

        k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, k3, iterations=1)

        if scale < 1.0:
            fg_mask = cv2.resize(fg_mask, (w, h), interpolation=cv2.INTER_LINEAR)

        alpha = cv2.GaussianBlur(fg_mask, (3, 3), 0)
        arr[:, :, 3] = np.minimum(arr[:, :, 3], alpha)
        out_img = QImage(arr.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
        return True, out_img.convertToFormat(QImage.Format_ARGB32), "자유형 누끼가 완료되었습니다. (누끼 더 제거/추가 브러시로 미세 보정 가능)"
    except Exception as e:
        return False, qimage, f"자유형 누끼 오류: {e}"


def compute_smart_object_mask(
    qimage: QImage,
    pos_strokes: List[List[Tuple[float, float]]],
    neg_strokes: List[List[Tuple[float, float]]],
    ai_prob_cache: Optional[Any] = None,
) -> Tuple[bool, Optional[Any], List[List[Tuple[float, float]]], Optional[Any], str]:
    """
    Smart click/scribble edge-aware person & object segmentation:
    - Left-click/drag marks the target person/object (+).
    - Right-click/drag marks background to exclude (-).
    - Combines local u2netp AI saliency (when clicked on a recognized subject) with
      zoomed local AI + LAB color/edge-bounded GrabCut (when clicked on secondary/small objects).
    Returns: (ok, alpha_u8 (H, W), contour_polys, ai_prob_full, msg)
    """
    try:
        import cv2
        import numpy as np

        if not pos_strokes:
            return False, None, [], ai_prob_cache, "인물이나 물건을 먼저 클릭하거나 드래그해 주세요."

        arr, w, h = _qimage_to_rgba_array(qimage)
        if w < 10 or h < 10:
            return False, None, [], ai_prob_cache, "이미지가 너무 작습니다."
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)

        # Compute or reuse full-image AI saliency map
        ai_prob_full = ai_prob_cache
        if ai_prob_full is None or ai_prob_full.shape[:2] != (h, w):
            ai_prob_full = predict_ai_saliency(bgr)

        # Work at interactive resolution (max 760px)
        max_side = 760
        scale = min(1.0, max_side / float(max(w, h)))
        sw = max(10, int(round(w * scale)))
        sh = max(10, int(round(h * scale)))
        work_bgr = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA) if scale < 1.0 else bgr
        ai_prob = cv2.resize(ai_prob_full, (sw, sh), interpolation=cv2.INTER_LINEAR) if ai_prob_full is not None else np.zeros((sh, sw), dtype=np.float32)

        def draw_strokes(strokes, radius: int):
            m = np.zeros((sh, sw), dtype=np.uint8)
            for st in strokes:
                if not st:
                    continue
                pts = [(max(0, min(sw - 1, int(round(x * scale)))), max(0, min(sh - 1, int(round(y * scale))))) for x, y in st]
                if len(pts) == 1:
                    cv2.circle(m, pts[0], radius, 255, -1)
                else:
                    for i in range(len(pts) - 1):
                        cv2.line(m, pts[i], pts[i + 1], 255, radius * 2)
            return m

        seed_r = max(4, int(round(min(sw, sh) * 0.012)))
        pos_mask = draw_strokes(pos_strokes, seed_r)
        neg_mask = draw_strokes(neg_strokes, seed_r)
        # Ensure positive and negative never overlap (latest negative wins on overlap only if neg exists, else pos)
        if np.any(neg_mask):
            pos_mask[neg_mask > 0] = 0

        if not np.any(pos_mask):
            return False, None, [], ai_prob_full, "선택 영역이 비어 있습니다."

        # Check whether user clicked on a strong AI-detected foreground object
        ai_bin = (ai_prob >= 0.38).astype(np.uint8) * 255
        # Gently open slightly to separate barely-touching objects
        ai_bin_sep = cv2.morphologyEx(ai_bin, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), iterations=1)
        num_l, labels, stats, _ = cv2.connectedComponentsWithStats(ai_bin_sep, connectivity=8)

        touched_labels = set(int(v) for v in np.unique(labels[pos_mask > 0]) if v > 0)
        ai_selected = np.zeros((sh, sw), dtype=np.uint8)
        for lbl in touched_labels:
            ai_selected[labels == lbl] = 255

        # Also check if all positive strokes lie inside the AI-selected object(s)
        pos_total = int(np.count_nonzero(pos_mask))
        pos_in_ai = int(np.count_nonzero((pos_mask > 0) & (ai_selected > 0)))
        fully_ai_covered = bool(touched_labels) and (pos_in_ai >= int(pos_total * 0.70))

        alpha_work: Optional[Any] = None

        # Fast-path 1: Pure AI object click with no negative corrections and positive clicks all on AI object(s)
        if fully_ai_covered and not np.any(neg_mask):
            dil = cv2.dilate(ai_selected, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)), iterations=1)
            local_prob = ai_prob * (dil.astype(np.float32) / 255.0)
            soft = np.clip((local_prob - 0.14) / 0.72, 0.0, 1.0)
            alpha_work = (soft * 255.0).astype(np.uint8)
        else:
            # Hybrid AI + Edge-Aware LAB Affinity + GrabCut refinement
            smooth_bgr = cv2.bilateralFilter(work_bgr, d=7, sigmaColor=40, sigmaSpace=40)
            gc_mask = np.full((sh, sw), cv2.GC_PR_BGD, dtype=np.uint8)

            # Edge-bounded color affinity around positive seeds (great for crisp objects like signs, boxes, props!)
            lab = cv2.cvtColor(smooth_bgr, cv2.COLOR_BGR2LAB)
            edges = cv2.Canny(smooth_bgr, 60, 150)
            edge_wall = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
            flood_region = np.zeros((sh, sw), dtype=np.uint8)
            for st in pos_strokes:
                if not st:
                    continue
                sx = max(0, min(sw - 1, int(round(st[len(st) // 2][0] * scale))))
                sy = max(0, min(sh - 1, int(round(st[len(st) // 2][1] * scale))))
                ff = np.zeros((sh + 2, sw + 2), dtype=np.uint8)
                ff[1:-1, 1:-1] = np.where(edge_wall > 0, 1, 0).astype(np.uint8)
                ff[sy + 1, sx + 1] = 0
                try:
                    cv2.floodFill(
                        lab,
                        ff,
                        (sx, sy),
                        (0, 0, 0),
                        (18, 18, 18),
                        (18, 18, 18),
                        flags=4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8),
                    )
                    ff_inner = (ff[1:-1, 1:-1] == 255).astype(np.uint8) * 255
                    # Avoid runaway flood covering > 55% of whole image
                    if int(np.count_nonzero(ff_inner)) < int(sw * sh * 0.55):
                        flood_region = cv2.bitwise_or(flood_region, ff_inner)
                except Exception:
                    pass

            if touched_labels:
                dil = cv2.dilate(ai_selected, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19)), iterations=1)
                gc_mask[(dil == 0) & (ai_prob < 0.08)] = cv2.GC_BGD
                gc_mask[ai_selected > 0] = cv2.GC_PR_FGD
                gc_mask[(ai_selected > 0) & (ai_prob >= 0.80)] = cv2.GC_FGD
                if np.any(flood_region):
                    gc_mask[flood_region > 0] = cv2.GC_PR_FGD
            else:
                # Secondary / non-salient object: also run zoomed local AI around positive strokes
                pys, pxs = np.where(pos_mask > 0)
                bx0, bx1 = int(pxs.min()), int(pxs.max())
                by0, by1 = int(pys.min()), int(pys.max())
                pad = max(70, int(min(sw, sh) * 0.28))
                cx0, cy0 = max(0, bx0 - pad), max(0, by0 - pad)
                cx1, cy1 = min(sw, bx1 + pad), min(sh, by1 + pad)

                # Border far outside the local search box is definite background
                far_pad = max(120, int(min(sw, sh) * 0.42))
                fx0, fy0 = max(0, bx0 - far_pad), max(0, by0 - far_pad)
                fx1, fy1 = min(sw, bx1 + far_pad), min(sh, by1 + far_pad)
                gc_mask[:, :] = cv2.GC_BGD
                gc_mask[fy0:fy1, fx0:fx1] = cv2.GC_PR_BGD

                # Zoomed local AI prediction
                if (cx1 - cx0) >= 32 and (cy1 - cy0) >= 32:
                    local_ai = predict_ai_saliency(work_bgr[cy0:cy1, cx0:cx1])
                    if local_ai is not None:
                        loc_full = np.zeros((sh, sw), dtype=np.float32)
                        loc_full[cy0:cy1, cx0:cx1] = local_ai
                        loc_bin = (loc_full >= 0.42).astype(np.uint8) * 255
                        ln, ll, _, _ = cv2.connectedComponentsWithStats(loc_bin, connectivity=8)
                        l_touched = set(int(v) for v in np.unique(ll[pos_mask > 0]) if v > 0)
                        for lbl in l_touched:
                            gc_mask[ll == lbl] = cv2.GC_PR_FGD

                if np.any(flood_region):
                    gc_mask[flood_region > 0] = cv2.GC_PR_FGD

            # Always enforce user's explicit positive/negative strokes
            gc_mask[pos_mask > 0] = cv2.GC_FGD
            if np.any(neg_mask):
                gc_mask[neg_mask > 0] = cv2.GC_BGD
            elif not np.any(gc_mask == cv2.GC_BGD):
                # Guarantee at least border pixels are definite BG so GrabCut converges cleanly
                b = max(3, int(min(sw, sh) * 0.02))
                border = np.zeros((sh, sw), dtype=np.uint8)
                border[:b, :] = 1
                border[-b:, :] = 1
                border[:, :b] = 1
                border[:, -b:] = 1
                border[pos_mask > 0] = 0
                gc_mask[border > 0] = cv2.GC_BGD

            try:
                bgd_model = np.zeros((1, 65), np.float64)
                fgd_model = np.zeros((1, 65), np.float64)
                cv2.grabCut(smooth_bgr, gc_mask, None, bgd_model, fgd_model, 5, cv2.GC_INIT_WITH_MASK)
                fg_bin = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
            except Exception:
                fg_bin = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)

            # Keep only connected components actually touching positive strokes (prevents distant stray islands)
            cn, cl, _, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
            keep_lbls = set(int(v) for v in np.unique(cl[pos_mask > 0]) if v > 0)
            if keep_lbls:
                clean_fg = np.zeros_like(fg_bin)
                for lbl in keep_lbls:
                    clean_fg[cl == lbl] = 255
                fg_bin = clean_fg

            k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            fg_bin = cv2.morphologyEx(fg_bin, cv2.MORPH_CLOSE, k3, iterations=1)
            alpha_work = cv2.GaussianBlur(fg_bin, (3, 3), 0)

        # Resize mask back to original image dimensions
        alpha_full = cv2.resize(alpha_work, (w, h), interpolation=cv2.INTER_LINEAR) if scale < 1.0 else alpha_work
        alpha_full = cv2.GaussianBlur(alpha_full, (3, 3), 0)

        # Extract smooth contour polylines for live preview overlay
        bin_for_cnt = (alpha_work >= 120).astype(np.uint8) * 255
        cnts, _ = cv2.findContours(bin_for_cnt, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        inv_s = 1.0 / scale
        polys: List[List[Tuple[float, float]]] = []
        for c in cnts:
            if cv2.contourArea(c) < 25:
                continue
            eps = max(1.0, 0.002 * cv2.arcLength(c, True))
            approx = cv2.approxPolyDP(c, eps, True)
            pts = [(float(pt[0][0]) * inv_s, float(pt[0][1]) * inv_s) for pt in approx]
            if len(pts) >= 3:
                polys.append(pts)

        if int(np.count_nonzero(alpha_full >= 120)) < 15:
            return False, None, [], ai_prob_full, "선택 영역을 인식하지 못했습니다. 대상 위를 조금 더 드래그해 보세요."

        return True, alpha_full, polys, ai_prob_full, "테두리를 자동 인식했습니다! (좌클릭: 추가 / 우클릭: 제외 / Enter: 배경 제거)"
    except Exception as e:
        return False, None, [], ai_prob_cache, f"스마트 누끼 오류: {e}"


def apply_alpha_mask_to_image(orig_qimage: QImage, alpha_u8: Any, invert: bool = False) -> QImage:
    """Apply alpha mask (or inverted mask to restore background & remove object) onto original image."""
    import cv2
    import numpy as np

    arr, w, h = _qimage_to_rgba_array(orig_qimage)
    mask = alpha_u8
    if mask.shape[:2] != (h, w):
        mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_LINEAR)
    eff = (255 - mask) if invert else mask
    arr[:, :, 3] = np.minimum(arr[:, :, 3], eff)
    return _rgba_array_to_qimage(arr)


def invert_cutout_against_original(current_qimage: QImage, orig_qimage: QImage) -> Tuple[bool, QImage, str]:
    """Flip transparent <-> opaque pixels against original pre-cutout image (배경 ↔ 객체 반전)."""
    try:
        import numpy as np

        cur_arr, w, h = _qimage_to_rgba_array(current_qimage)
        orig_arr, ow, oh = _qimage_to_rgba_array(orig_qimage)
        if (w, h) != (ow, oh):
            return False, current_qimage, "원본 이미지 크기가 달라 반전할 수 없습니다."
        cur_alpha = cur_arr[:, :, 3]
        if int(np.count_nonzero(cur_alpha < 250)) == 0:
            return False, current_qimage, "먼저 누끼(배경제거)를 적용한 뒤 반전할 수 있습니다."
        out_arr = orig_arr.copy()
        out_arr[:, :, 3] = np.minimum(orig_arr[:, :, 3], 255 - cur_alpha)
        return True, _rgba_array_to_qimage(out_arr), "누끼 선택이 반전되었습니다 (배경 ↔ 객체 뒤집기 완료)"
    except Exception as e:
        return False, current_qimage, f"누끼 반전 오류: {e}"


# ---------------------------------------------------------------------------
# AI image quality enhancement (Real-ESRGAN general x4v3, 100% offline)
# ---------------------------------------------------------------------------
UPSCALE_PRESETS = {
    "HD": ("HD 급 (720p · 긴 변 1280px)", 1280),
    "FHD": ("FHD 급 (1080p · 긴 변 1920px · 추천)", 1920),
    "QHD": ("QHD / 2K 급 (1440p · 긴 변 2560px)", 2560),
    "4K": ("4K UHD 급 (2160p · 긴 변 3840px · 최고화질)", 3840),
    "ORIG": ("원본 크기 유지 (해상도 고정 · 선명도만 AI 복원)", 0),
}
UPSCALE_STRENGTHS = {
    "low": ("약하게 (자연스러운 피부·사진 보정)", 0.58),
    "medium": ("보통 (화면 캡처·사진 균형 · 추천)", 0.85),
    "high": ("강하게 (글자·경계선 최대 선명화)", 1.00),
}


def _get_esrgan_net():
    global _ESRGAN_NET, _ESRGAN_TRIED
    if _ESRGAN_NET is not None:
        return _ESRGAN_NET
    if _ESRGAN_TRIED:
        return None
    _ESRGAN_TRIED = True
    try:
        import cv2

        bases = []
        if hasattr(sys, "_MEIPASS"):
            bases.append(getattr(sys, "_MEIPASS"))
        bases.append(os.path.dirname(os.path.abspath(__file__)))
        for b in bases:
            cand = os.path.join(b, "models", "realesr-general-x4v3.onnx")
            if os.path.isfile(cand):
                _ESRGAN_NET = cv2.dnn.readNetFromONNX(cand)
                break
    except Exception:
        _ESRGAN_NET = None
    return _ESRGAN_NET


def compute_upscale_size(w: int, h: int, preset: str) -> Tuple[int, int]:
    if preset == "ORIG":
        return w, h
    target = UPSCALE_PRESETS.get(preset, UPSCALE_PRESETS["FHD"])[1]
    if target <= 0:
        return w, h
    scale = max(1.0, target / float(max(1, max(w, h))))
    return max(1, int(round(w * scale))), max(1, int(round(h * scale)))


def _esrgan_x4_tiled(bgr, net, progress=None, tile: int = 160, pad: int = 12):
    import cv2
    import numpy as np

    h, w = bgr.shape[:2]
    out = np.zeros((h * 4, w * 4, 3), dtype=np.float32)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    xs = list(range(0, w, tile))
    ys = list(range(0, h, tile))
    total = len(xs) * len(ys)
    done = 0
    for y0 in ys:
        for x0 in xs:
            x1, y1 = min(w, x0 + tile), min(h, y0 + tile)
            px0, py0 = max(0, x0 - pad), max(0, y0 - pad)
            px1, py1 = min(w, x1 + pad), min(h, y1 + pad)
            blob = rgb[py0:py1, px0:px1].transpose(2, 0, 1)[None, ...].copy()
            net.setInput(blob)
            res = net.forward()[0].transpose(1, 2, 0)
            cx0, cy0 = (x0 - px0) * 4, (y0 - py0) * 4
            out[y0 * 4 : y1 * 4, x0 * 4 : x1 * 4] = res[cy0 : cy0 + (y1 - y0) * 4, cx0 : cx0 + (x1 - x0) * 4]
            done += 1
            if progress is not None:
                if progress(done, total) is False:
                    return None
    return cv2.cvtColor((np.clip(out, 0.0, 1.0) * 255.0).astype(np.uint8), cv2.COLOR_RGB2BGR)


def ai_enhance_image(qimage: QImage, preset: str = "FHD", strength: str = "medium", progress=None) -> Tuple[bool, QImage, str]:
    """HD~4K AI quality enhancement. Output long side = preset target (never smaller than the original)."""
    try:
        import cv2
        import numpy as np

        net = _get_esrgan_net()
        if net is None:
            return False, qimage, "AI 화질 개선 모델을 찾을 수 없습니다."
        arr, w, h = _qimage_to_rgba_array(qimage)
        ow, oh = compute_upscale_size(w, h, preset)
        mix = UPSCALE_STRENGTHS.get(strength, UPSCALE_STRENGTHS["medium"])[1]
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
        alpha = arr[:, :, 3]

        # Preserve 100% of original capture pixels up to 960px long side; cap larger inputs to 960px so x4 = 3840px (4K) fast on CPU
        long_side = max(w, h)
        max_in_long = 960
        if long_side > max_in_long:
            in_scale = max_in_long / float(long_side)
            src = cv2.resize(bgr, (max(8, int(round(w * in_scale))), max(8, int(round(h * in_scale)))), interpolation=cv2.INTER_AREA)
        else:
            src = bgr

        ai = _esrgan_x4_tiled(src, net, progress=progress)
        if ai is None:
            return False, qimage, "사용자가 취소했습니다."
        # If tiny capture (< 480px) is upscaled to 4K (3840px, > 4x), run a quick 2nd AI pass capped at 960px for crisp 4K edges
        if max(ow, oh) > max(ai.shape[1], ai.shape[0]) * 1.35:
            mid_scale = min(1.0, 960.0 / float(max(ai.shape[1], ai.shape[0])))
            mid = cv2.resize(ai, (max(8, int(round(ai.shape[1] * mid_scale))), max(8, int(round(ai.shape[0] * mid_scale)))), interpolation=cv2.INTER_AREA) if mid_scale < 1.0 else ai
            ai2 = _esrgan_x4_tiled(mid, net, progress=None)
            if ai2 is not None:
                ai = ai2
        ai = cv2.resize(ai, (ow, oh), interpolation=cv2.INTER_AREA if ai.shape[1] > ow else cv2.INTER_LANCZOS4)
        base = cv2.resize(bgr, (ow, oh), interpolation=cv2.INTER_LANCZOS4)
        out = cv2.addWeighted(ai, mix, base, 1.0 - mix, 0)
        if mix >= 0.99:
            blur = cv2.GaussianBlur(out, (0, 0), 1.2)
            out = cv2.addWeighted(out, 1.25, blur, -0.25, 0)
        a_up = cv2.resize(alpha, (ow, oh), interpolation=cv2.INTER_LANCZOS4)
        rgba = cv2.cvtColor(out, cv2.COLOR_BGR2RGBA)
        rgba[:, :, 3] = a_up
        res = _rgba_array_to_qimage(np.ascontiguousarray(rgba))
        return True, res, f"AI 화질 개선 완료: {w}×{h} → {ow}×{oh}"
    except Exception as e:
        return False, qimage, f"AI 화질 개선 오류: {e}"
