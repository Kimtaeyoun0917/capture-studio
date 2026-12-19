import time
from typing import Optional

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from icons import get_icon
from ocr_ai import UPSCALE_PRESETS, UPSCALE_STRENGTHS, ai_enhance_image, compute_upscale_size


class SplitCompareView(QWidget):
    """Interactive Before (Left) / After (Right) split-screen comparison slider."""

    def __init__(self, orig_img: QImage, parent=None):
        super().__init__(parent)
        self.orig_img = orig_img
        self.enhanced_img: Optional[QImage] = None
        self.split_ratio = 0.50
        self.zoom_1to1 = False
        self._dragging = False
        self.setMinimumSize(620, 360)
        self.setCursor(Qt.SplitHCursor)

    def set_enhanced(self, img: Optional[QImage]):
        self.enhanced_img = img
        self.update()

    def set_zoom_1to1(self, enabled: bool):
        self.zoom_1to1 = enabled
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._update_split(event.pos().x())

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._update_split(event.pos().x())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = False

    def _update_split(self, x: int):
        self.split_ratio = max(0.05, min(0.95, x / float(max(1, self.width()))))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor("#E2E8F0"))

        target_img = self.enhanced_img if self.enhanced_img is not None else self.orig_img
        tw, th = max(1, target_img.width()), max(1, target_img.height())

        if self.zoom_1to1:
            # Show center crop at 1:1 target pixels so sharpness difference is dramatic!
            cw, ch = min(tw, w - 16), min(th, h - 16)
            sx = max(0, (tw - cw) // 2)
            sy = max(0, (th - ch) // 2)
            src_after = QRectF(sx, sy, cw, ch)
            scale_x = self.orig_img.width() / float(tw)
            scale_y = self.orig_img.height() / float(th)
            src_before = QRectF(sx * scale_x, sy * scale_y, cw * scale_x, ch * scale_y)
            dst_rect = QRectF((w - cw) / 2.0, (h - ch) / 2.0, cw, ch)
        else:
            fit = min((w - 20) / float(tw), (h - 20) / float(th))
            dw, dh = tw * fit, th * fit
            dst_rect = QRectF((w - dw) / 2.0, (h - dh) / 2.0, dw, dh)
            src_after = QRectF(0, 0, tw, th)
            src_before = QRectF(0, 0, self.orig_img.width(), self.orig_img.height())

        # Checkerboard behind image for transparent PNGs
        tile = 14
        p.save()
        p.setClipRect(dst_rect)
        p.fillRect(dst_rect, QColor("#FFFFFF"))
        for yy in range(int(dst_rect.top()), int(dst_rect.bottom()) + 1, tile):
            for xx in range(int(dst_rect.left()), int(dst_rect.right()) + 1, tile):
                if (((xx - int(dst_rect.left())) // tile) + ((yy - int(dst_rect.top())) // tile)) % 2 == 1:
                    p.fillRect(xx, yy, tile, tile, QColor("#CBD5E1"))
        p.restore()

        if self.enhanced_img is None:
            p.drawImage(dst_rect, self.orig_img, src_before)
            p.fillRect(QRectF(dst_rect.left() + 10, dst_rect.top() + 10, 290, 28), QColor(15, 23, 42, 195))
            p.setPen(QColor("#F8FAFC"))
            p.setFont(QFont("맑은 고딕", 10, QFont.Bold))
            p.drawText(QRectF(dst_rect.left() + 18, dst_rect.top() + 10, 274, 28), Qt.AlignVCenter, "원본 미리보기 ([미리보기] 클릭 시 전/후 비교)")
            return

        split_x = dst_rect.left() + dst_rect.width() * self.split_ratio

        # Left side: Original (Before)
        p.save()
        p.setClipRect(QRectF(0, 0, split_x, h))
        p.drawImage(dst_rect, self.orig_img, src_before)
        p.restore()

        # Right side: AI Enhanced (After)
        p.save()
        p.setClipRect(QRectF(split_x, 0, w - split_x, h))
        p.drawImage(dst_rect, self.enhanced_img, src_after)
        p.restore()

        # Vertical divider line + handle
        p.setPen(QPen(QColor("#FFFFFF"), 2.2))
        p.drawLine(QPointF(split_x, dst_rect.top()), QPointF(split_x, dst_rect.bottom()))
        cy = dst_rect.center().y()
        p.setBrush(QColor("#7C3AED"))
        p.setPen(QPen(QColor("#FFFFFF"), 2.0))
        p.drawEllipse(QPointF(split_x, cy), 15, 15)
        p.setFont(QFont("맑은 고딕", 9, QFont.Bold))
        p.drawText(QRectF(split_x - 15, cy - 15, 30, 30), Qt.AlignCenter, "◀▶")

        # Corner badges
        p.setFont(QFont("맑은 고딕", 10, QFont.Bold))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 195))
        p.drawRoundedRect(QRectF(dst_rect.left() + 10, dst_rect.top() + 10, 74, 26), 5, 5)
        p.setBrush(QColor(109, 40, 217, 215))
        p.drawRoundedRect(QRectF(dst_rect.right() - 108, dst_rect.top() + 10, 98, 26), 5, 5)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(dst_rect.left() + 10, dst_rect.top() + 10, 74, 26), Qt.AlignCenter, "원본")
        p.drawText(QRectF(dst_rect.right() - 108, dst_rect.top() + 10, 98, 26), Qt.AlignCenter, "✨ AI 개선")


class UpscaleDialog(QDialog):
    """AI 화질 개선 (HD ~ 4K) with level selection and interactive Before/After split preview."""

    def __init__(self, src_image: QImage, preset: str = "FHD", strength: str = "medium", parent=None):
        super().__init__(parent)
        self.src = src_image
        self.result_image: Optional[QImage] = None
        self._cached_key = None
        self._cancel_requested = False

        self.setWindowTitle("Capture Studio - AI 화질 개선 (HD ~ 4K)")
        self.setWindowIcon(get_icon("ai", "#7C3AED", 28))
        self.resize(820, 620)
        self.setStyleSheet(
            """
            QDialog { background: #F8FAFC; color: #0F172A; }
            QLabel, QCheckBox { color: #1E293B; font-family: '맑은 고딕'; font-size: 12px; }
            QComboBox {
                background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 6px;
                padding: 5px 10px; font-family: '맑은 고딕'; font-size: 12px;
            }
            QPushButton {
                background: #7C3AED; color: #FFFFFF; border: none; border-radius: 6px;
                padding: 8px 16px; font-family: '맑은 고딕'; font-weight: bold; font-size: 12px;
            }
            QPushButton:hover { background: #6D28D9; }
            QProgressBar {
                border: 1px solid #CBD5E1; border-radius: 5px; background: #FFFFFF;
                text-align: center; font-family: '맑은 고딕'; font-size: 11px; height: 18px;
            }
            QProgressBar::chunk { background-color: #7C3AED; border-radius: 4px; }
            """
        )

        v = QVBoxLayout(self)
        v.setSpacing(10)
        v.setContentsMargins(14, 12, 14, 12)

        # Top control card
        ctrl = QFrame()
        ctrl.setObjectName("ctrlCard")
        ctrl.setStyleSheet("QFrame#ctrlCard { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; }")
        c_lay = QVBoxLayout(ctrl)
        c_lay.setContentsMargins(12, 10, 12, 10)
        c_lay.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("화질 수준:"))
        self.preset_cb = QComboBox()
        for key, (label, _) in UPSCALE_PRESETS.items():
            self.preset_cb.addItem(label, key)
        self.preset_cb.setCurrentIndex(max(0, self.preset_cb.findData(preset)))
        row1.addWidget(self.preset_cb, 1)

        row1.addWidget(QLabel("개선 강도:"))
        self.strength_cb = QComboBox()
        for key, (label, _) in UPSCALE_STRENGTHS.items():
            self.strength_cb.addItem(label, key)
        self.strength_cb.setCurrentIndex(max(0, self.strength_cb.findData(strength)))
        row1.addWidget(self.strength_cb, 1)

        self.preview_btn = QPushButton("🔍 전/후 비교 미리보기")
        self.preview_btn.setStyleSheet("background: #2563EB;")
        self.preview_btn.clicked.connect(self._generate_preview)
        row1.addWidget(self.preview_btn)
        c_lay.addLayout(row1)

        row2 = QHBoxLayout()
        self.info_lbl = QLabel("")
        self.info_lbl.setStyleSheet("color: #1D4ED8; font-weight: bold;")
        row2.addWidget(self.info_lbl)
        row2.addStretch()

        self.zoom_chk = QCheckBox("100% 실제 픽셀 확대 비교 (글자·경계선 확인)")
        self.zoom_chk.setChecked(True)
        row2.addWidget(self.zoom_chk)
        c_lay.addLayout(row2)
        v.addWidget(ctrl)

        # Center interactive Before/After split comparison view
        self.compare_view = SplitCompareView(self.src, self)
        self.compare_view.set_zoom_1to1(True)
        self.zoom_chk.toggled.connect(self.compare_view.set_zoom_1to1)
        v.addWidget(self.compare_view, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        v.addWidget(self.progress)

        # Footer
        btns = QHBoxLayout()
        note = QLabel("🔒 내장 Real-ESRGAN AI로 100% 오프라인 실행 (외부 전송 없음 · 적용 후 Ctrl+Z 되돌리기 가능)")
        note.setStyleSheet("color: #64748B; font-size: 11px;")
        btns.addWidget(note)
        btns.addStretch()

        self.apply_btn = QPushButton("✨ AI 화질 개선 적용")
        self.apply_btn.setStyleSheet("background: #059669;")
        self.apply_btn.clicked.connect(self._apply)
        self.cancel_btn = QPushButton("취소")
        self.cancel_btn.setStyleSheet("background: #64748B;")
        self.cancel_btn.clicked.connect(self._on_cancel)
        btns.addWidget(self.apply_btn)
        btns.addWidget(self.cancel_btn)
        v.addLayout(btns)

        self.preset_cb.currentIndexChanged.connect(self._on_option_changed)
        self.strength_cb.currentIndexChanged.connect(self._on_option_changed)
        self._update_info()

    def selected(self):
        return self.preset_cb.currentData(), self.strength_cb.currentData()

    def _on_option_changed(self):
        self._update_info()

    def _update_info(self):
        ow, oh = compute_upscale_size(self.src.width(), self.src.height(), self.preset_cb.currentData())
        self.info_lbl.setText(f"해상도 변화: {self.src.width()} × {self.src.height()}  →  {ow} × {oh}")

    def _run_engine(self) -> bool:
        preset, strength = self.selected()
        if self.result_image is not None and self._cached_key == (preset, strength):
            return True

        self._cancel_requested = False
        self.preview_btn.setEnabled(False)
        self.apply_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress.show()
        QApplication.processEvents()
        t0 = time.time()

        def _cb(done, total):
            self.progress.setValue(int(done * 100 / max(1, total)))
            QApplication.processEvents()
            return not self._cancel_requested

        ok, out, msg = ai_enhance_image(self.src, preset, strength, progress=_cb)
        elapsed = time.time() - t0
        self.progress.hide()
        self.preview_btn.setEnabled(True)
        self.apply_btn.setEnabled(True)

        if ok:
            self.result_image = out
            self._cached_key = (preset, strength)
            self.compare_view.set_enhanced(out)
            self.info_lbl.setText(
                f"✓ {msg} ({elapsed:.1f}초 · 가운데 ◀▶ 바를 드래그해 원본과 비교)"
            )
            return True
        self.info_lbl.setText(msg)
        return False

    def _generate_preview(self):
        self._run_engine()

    def _apply(self):
        if self._run_engine():
            self.accept()

    def _on_cancel(self):
        self._cancel_requested = True
        self.reject()
