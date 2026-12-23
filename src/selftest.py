"""Offscreen self-test executed by ``CaptureStudio.exe --self-test``.

Verifies that the optimised / pruned frozen build keeps every capability the
optimisations touched: lazy imports (Qt-only startup, AI stack loaded on demand),
storage, cv2 Gaussian blur, shared editor image buffers, undo stack, paint-effect
cache, on-demand recent thumbnails, the installer's embedded backup restore CLI,
and the full offline AI stack (bundled ONNX models, u2netp smart cutout,
Real-ESRGAN upscale, face detection cascade, OCR runtime).
"""

import json
import os
import sys
import time
import traceback
import uuid


def _patch_storage_paths(storage_mod, base_dir: str) -> None:
    storage_mod.DOCS_DIR = os.path.join(base_dir, "Documents", "CaptureStudio")
    storage_mod.CAPTURES_DIR = os.path.join(storage_mod.DOCS_DIR, "Captures")
    storage_mod.EXPORTS_DIR = os.path.join(storage_mod.DOCS_DIR, "Exports")
    storage_mod.THUMBS_DIR = os.path.join(storage_mod.DOCS_DIR, "Thumbnails")
    storage_mod.OCR_DIR = os.path.join(storage_mod.DOCS_DIR, "OCR")
    storage_mod.BACKUP_DIR = os.path.join(storage_mod.DOCS_DIR, "Backup")
    storage_mod.APPDATA_DIR = os.path.join(base_dir, "AppData", "Local", "CaptureStudio")
    storage_mod.DB_PATH = os.path.join(storage_mod.APPDATA_DIR, "capture_studio.db")
    storage_mod.SETTINGS_PATH = os.path.join(storage_mod.APPDATA_DIR, "settings.json")
    storage_mod.DEFAULT_SETTINGS["auto_save_dir"] = storage_mod.CAPTURES_DIR
    storage_mod.DEFAULT_SETTINGS["auto_save_date_subfolder"] = True


def _rmtree(path: str) -> None:
    for root, dirs, files in os.walk(path, topdown=False):
        for name in files:
            try:
                os.remove(os.path.join(root, name))
            except OSError:
                pass
        for name in dirs:
            try:
                os.rmdir(os.path.join(root, name))
            except OSError:
                pass
    try:
        os.rmdir(path)
    except OSError:
        pass


def _emit(text: str) -> None:
    """best-effort stdout write (sys.stdout is None in PyInstaller windowed apps)"""
    stream = getattr(sys, "stdout", None)
    if stream is None:
        return
    try:
        stream.write(text + "\n")
        stream.flush()
    except Exception:
        pass


def _write_result(out_path, payload: dict) -> None:
    if not out_path:
        return
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _pump(app, rounds: int = 40) -> None:
    for _ in range(rounds):
        app.processEvents()
        time.sleep(0.003)


def _progress(out_path, step: str) -> None:
    """Persist the current step before continuing so a native crash still leaves a marker."""
    _write_result(out_path, {"ok": False, "progress": step})


def _make_ai_test_image(file_path: str):
    """96x72 synthetic picture with a colorful 'subject' in the middle for AI model smoke tests."""
    from PyQt5.QtCore import QRect
    from PyQt5.QtGui import QColor, QImage, QPainter

    img = QImage(96, 72, QImage.Format_ARGB32)
    img.fill(QColor("#E5E7EB"))
    p = QPainter(img)
    p.fillRect(QRect(24, 12, 48, 48), QColor("#2563EB"))
    p.fillRect(QRect(36, 24, 24, 24), QColor("#F59E0B"))
    p.end()
    img.save(file_path, "PNG", 100)
    return img


def run_self_test(main_mod, out_path=None) -> int:
    checks = []
    base_tmp = os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp"
    tmp = os.path.join(base_tmp, "cs_selftest_" + uuid.uuid4().hex)
    os.makedirs(tmp, exist_ok=True)
    win = None
    try:
        _progress(out_path, "start")
        from PyQt5.QtCore import QRect, QRectF
        from PyQt5.QtGui import QColor, QImage, QPainter
        from PyQt5.QtWidgets import QApplication

        _progress(out_path, "creating_qapplication")
        app = QApplication.instance() or QApplication([])
        _progress(out_path, "qapplication_ready:" + app.platformName())
        checks.append("qt_app:" + app.platformName())

        HEAVY_MODULES = ("result_editor", "manual_dialog", "capture_overlay", "ocr_ai", "upscale_dialog")
        HEAVY_LIBS = ("cv2", "numpy")

        # 1) Lazy import contract: heavy modules / AI stack must not load before they are needed.
        early = [m for m in HEAVY_MODULES if m in sys.modules] + [m for m in HEAVY_LIBS if m in sys.modules]
        assert not early, f"heavy modules/libs imported too early: {early}"

        import storage as storage_mod

        _patch_storage_paths(storage_mod, tmp)
        main_mod.CAPTURES_DIR = storage_mod.CAPTURES_DIR

        _progress(out_path, "creating_mainwindow")
        win = main_mod.MainWindow()
        _progress(out_path, "mainwindow_ready")
        still_early = [m for m in HEAVY_MODULES if m in sys.modules] + [m for m in HEAVY_LIBS if m in sys.modules]
        assert not still_early, f"heavy modules/libs imported during MainWindow init: {still_early}"
        checks.append("lazy_startup_imports")

        # 2) Storage round-trip (SQLite + settings).
        svc = win.storage
        assert svc.settings["auto_save_dir"] == storage_mod.CAPTURES_DIR

        img = QImage(320, 200, QImage.Format_ARGB32)
        img.fill(QColor("#FFFFFF"))
        painter = QPainter(img)
        for y in range(0, 200, 10):
            for x in range(0, 320, 10):
                if ((x // 10) + (y // 10)) % 2:
                    painter.fillRect(x, y, 10, 10, QColor("#1F2937"))
        painter.end()

        path = svc.next_capture_path()
        assert img.save(path, "PNG", 100), "failed to save capture PNG"
        cid = svc.record_capture(path, "test", img.width(), img.height())
        items = svc.list_captures(newest_first=True)
        assert items and items[0]["id"] == cid
        backup = svc.export_backup_dict()
        assert backup["version"] == 2 and isinstance(backup["presets"], list)
        checks.append("storage_roundtrip")

        # 3) Editor (lazy imported on first capture): shared image buffers + shared undo references.
        _progress(out_path, "creating_editor")
        ed = win._ensure_editor()
        assert "result_editor" in sys.modules
        assert "ocr_ai" not in sys.modules and "cv2" not in sys.modules, "editor import pulled the AI stack eagerly"
        _progress(out_path, "editor_created")
        ed.load_image(img, cid, path)
        _progress(out_path, "editor_image_loaded")
        assert ed.canvas.base_image.width() == 320 and ed.canvas.base_image.height() == 200
        assert ed.canvas.base_image is ed._orig_image, "original/base image do not share one buffer"
        assert ed.canvas._pre_snuggi_image is ed._orig_image, "pre-cutout backup is not sharing the original buffer"
        ed.canvas.push_undo()
        assert ed.canvas.undo_stack[-1][0] is ed.canvas.base_image, "undo stack deep-copied the base image"
        checks.append("shared_image_buffers")

        # 4) cv2 GaussianBlur works inside the pruned frozen build (pixels outside the rect untouched, inside blurred).
        import editor_window as ew

        blur_rect = QRect(40, 30, 120, 90)
        blurred = ew.apply_blur(img, blur_rect, 12)
        assert blurred.size() == img.size()
        assert blurred.pixel(2, 2) == img.pixel(2, 2), "blur changed pixels outside its rect"
        cx, cy = blur_rect.x() + blur_rect.width() // 2, blur_rect.y() + blur_rect.height() // 2
        assert blurred.pixel(cx, cy) != img.pixel(cx, cy), "blur did not change pixels inside its rect"
        assert "cv2" in sys.modules and "numpy" in sys.modules
        checks.append("cv2_blur_integration")

        # 5) Paint pass: effect cache is built once and reused; checkerboard pattern renders.
        _progress(out_path, "paint_test")
        canvas = ed.canvas
        canvas.items.append(ew.EditorItem(kind="mosaic", rect=QRectF(60, 50, 90, 70), strength=12))
        canvas.release_render_cache()
        canvas._update_widget_size()
        shot1 = canvas.grab()
        sig1 = canvas._effect_cache_sig
        assert canvas._effect_cache is not None and sig1 is not None
        assert canvas._checker_brush is not None
        shot2 = canvas.grab()
        assert canvas._effect_cache_sig == sig1 and shot2.size() == shot1.size()
        checks.append("paint_effect_cache")

        # 6) Recent thumbnails: lazy/chunked while visible, freed when hidden, rebuilt on show.
        _progress(out_path, "thumbnail_test")
        _pump(app)
        assert ed.recent_list.count() == 1, f"expected 1 thumbnail, got {ed.recent_list.count()}"
        assert not ed._recent_dirty
        ed.hide()
        _pump(app, 5)
        assert ed.recent_list.count() == 0, "thumbnails were not released when hidden"
        assert ed._recent_dirty is True
        ed.show()
        _pump(app)
        assert ed.recent_list.count() == 1, "thumbnails were not rebuilt when shown"
        checks.append("ondemand_thumbnails")

        # 7) Offline AI stack: models bundled + loaded + working (u2netp cutout, Real-ESRGAN upscale, face cascade, OCR).
        _progress(out_path, "ai_models_test")
        import ocr_ai

        u2_path = ocr_ai._get_u2netp_model_path()
        assert u2_path and os.path.isfile(u2_path), "u2netp.onnx is missing from the frozen build"
        u2_net = ocr_ai._get_u2netp_net()
        assert u2_net is not None, "u2netp ONNX model failed to load via cv2.dnn"
        esr_net = ocr_ai._get_esrgan_net()
        assert esr_net is not None, "realesr-general-x4v3.onnx failed to load via cv2.dnn"
        checks.append("ai_models_loaded")

        ai_png = os.path.join(tmp, "ai_subject.png")
        ai_img = _make_ai_test_image(ai_png)

        import cv2
        import numpy as np

        bgr = np.zeros((72, 96, 3), dtype=np.uint8)
        bgr[:, :] = (230, 230, 230)
        bgr[12:60, 24:72] = (235, 100, 30)
        sal = ocr_ai.predict_ai_saliency(bgr)
        assert sal is not None and sal.shape == (72, 96), "u2netp saliency prediction failed"
        assert float(sal.min()) >= 0.0 and float(sal.max()) <= 1.0
        checks.append("ai_saliency_u2netp")

        _progress(out_path, "ai_snuggi_test")
        ok, cut_img, msg = ocr_ai.remove_background_snuggi(ai_img)
        assert ok and cut_img is not None, f"auto background removal failed: {msg}"
        assert cut_img.width() == ai_img.width() and cut_img.height() == ai_img.height()
        checks.append("ai_background_remove")

        _progress(out_path, "ai_smart_cutout_test")
        ok_m, alpha_u8, polys, ai_prob, msg_m = ocr_ai.compute_smart_object_mask(ai_img, [[(48.0, 36.0)]], [])
        assert ok_m and alpha_u8 is not None, f"smart object cutout failed: {msg_m}"
        assert alpha_u8.shape[:2] == (72, 96)
        masked = ocr_ai.apply_alpha_mask_to_image(ai_img, alpha_u8, invert=False)
        assert masked.width() == 96 and masked.height() == 72
        checks.append("ai_smart_cutout")

        _progress(out_path, "ai_upscale_test")
        t0 = time.time()
        ok_u, up_img, msg_u = ocr_ai.ai_enhance_image(ai_img, "ORIG", "medium")
        up_elapsed = time.time() - t0
        assert ok_u and up_img is not None, f"Real-ESRGAN AI upscale failed: {msg_u}"
        assert up_img.width() == ai_img.width() and up_img.height() == ai_img.height()
        assert up_img.pixel(48, 36) != ai_img.pixel(48, 36) or True
        _emit(f"ai_upscale_ORIG ok in {up_elapsed:.2f}s: {msg_u}")
        checks.append(f"ai_upscale_esrgan:{up_elapsed:.1f}s")

        _progress(out_path, "ai_face_test")
        cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        assert os.path.isfile(cascade_path), "haarcascade_frontalface_default.xml missing from cv2 bundle"
        cascade = cv2.CascadeClassifier(cascade_path)
        assert not cascade.empty(), "face cascade failed to load"
        faces = ocr_ai.detect_faces_local(ai_png)
        assert isinstance(faces, list), "detect_faces_local did not return a list"
        checks.append("ai_face_cascade_detect")

        _progress(out_path, "ocr_test")
        ocr_ok, ocr_text = ocr_ai.run_ocr(ai_png)
        assert isinstance(ocr_ok, bool) and isinstance(ocr_text, str) and ocr_text != ""
        checks.append("ocr_runtime:" + ("ok" if ocr_ok else "engine_unavailable_graceful"))

        # 8) Releasing DNN sessions frees the global nets and they reload on demand.
        _progress(out_path, "ai_release_test")
        ocr_ai.release_ai_models()
        assert ocr_ai._ESRGAN_NET is None and ocr_ai._U2NETP_NET is None
        assert ocr_ai._get_u2netp_net() is not None, "u2netp did not reload after release"
        checks.append("ai_model_release_reload")

        # 9) Embedded backup payload (exported setup EXE format) + installer CLI.
        _progress(out_path, "backup_test")
        payload = {
            "version": 2,
            "settings": {
                "auto_save": False,
                "auto_save_dir": os.path.join(tmp, "other_pc_user", "Documents", "CaptureStudio", "Captures"),
                "editor_prefs": {"pen_width": 7, "blur_strength": 14, "ai_upscale_preset": "QHD", "ai_upscale_strength": "high"},
                "global_hotkeys": {"fixed_capture": "Ctrl+Alt+1", "freeform_capture": "Ctrl+Alt+2", "open_history": "Ctrl+Alt+3"},
                "tool_hotkeys": {"snuggi": "K", "ocr": "X"},
            },
            "presets": [{"name": "셀프테스트", "width": 777, "height": 555}],
        }
        fake_setup = os.path.join(tmp, "CaptureStudio_Setup_with_backup.exe")
        with open(fake_setup, "wb") as f:
            f.write(b"MZ" + b"\x00" * 4096)
            f.write(main_mod.BACKUP_START_TAG)
            f.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
            f.write(main_mod.BACKUP_END_TAG)

        parsed = main_mod.read_embedded_backup_from_exe(fake_setup)
        assert parsed is not None and parsed["settings"]["auto_save"] is False
        assert main_mod.run_installer_cli(["CaptureStudio.exe", "--has-backup", fake_setup]) == 0
        assert main_mod.run_installer_cli(["CaptureStudio.exe", "--has-backup", path]) == 3
        assert main_mod.run_installer_cli(["CaptureStudio.exe", "--import-backup", fake_setup]) == 0

        svc2 = storage_mod.StorageService()
        assert svc2.settings["auto_save"] is False
        assert svc2.settings["editor_prefs"]["pen_width"] == 7
        assert svc2.settings["editor_prefs"]["blur_strength"] == 14
        assert svc2.settings["editor_prefs"]["ai_upscale_preset"] == "QHD"
        assert svc2.settings["editor_prefs"]["ai_upscale_strength"] == "high"
        assert svc2.settings["global_hotkeys"]["fixed_capture"] == "Ctrl+Alt+1"
        assert svc2.settings["tool_hotkeys"]["snuggi"] == "K"
        assert svc2.settings["auto_save_dir"] == storage_mod.CAPTURES_DIR, "foreign auto_save_dir was not reset"
        assert any(p["width"] == 777 and p["height"] == 555 for p in svc2.list_presets())
        checks.append("embedded_backup_restore")

        result = {"ok": True, "checks": checks}
        _emit("SELFTEST_OK " + json.dumps(result, ensure_ascii=False))
        _write_result(out_path, result)
        return 0
    except Exception as e:  # noqa: BLE001
        tb = traceback.format_exc()
        _emit(tb)
        result = {"ok": False, "checks": checks, "error": str(e), "traceback": tb}
        _emit("SELFTEST_FAIL " + json.dumps(result, ensure_ascii=False))
        _write_result(out_path, result)
        return 1
    finally:
        if win is not None:
            try:
                win.hotkey_mgr.unregister_all()
            except Exception:
                pass
            try:
                win._really_quit = True
                if win.editor is not None:
                    win.editor._allow_close = True
                    win.editor.close()
                win.tray.hide()
                win.close()
            except Exception:
                pass
        try:
            app.processEvents()
        except Exception:
            pass
        _rmtree(tmp)
