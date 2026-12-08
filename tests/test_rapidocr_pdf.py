"""RapidOCR path for PDFs: text layer first, rendered pages otherwise (no real OCR engine)."""
import subprocess
import sys
import types
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
from PIL import Image

from reimburse_web import app as _app  # noqa: F401  (import order: app wires upload_flow)
from reimburse_web import extract
from reimburse_web.extract import RapidOCRExtractor


class FakeResult:
    def __init__(self, txts):
        self.txts = txts
        self.boxes = [[[0, 10 * i], [90, 10 * i], [90, 10 * i + 8], [0, 10 * i + 8]] for i in range(len(txts))]
        self.scores = [0.9] * len(txts)


class FakeEngine:
    def __init__(self, pages):
        self.pages, self.calls = list(pages), []

    def __call__(self, img):
        self.calls.append(img)
        return FakeResult(self.pages.pop(0))


def use_engine(monkeypatch, engine):
    monkeypatch.setattr(RapidOCRExtractor, "_engine", engine)


def fake_pdf2image(monkeypatch, convert):
    mod = types.ModuleType("pdf2image")
    mod.convert_from_path = convert
    monkeypatch.setitem(sys.modules, "pdf2image", mod)


def test_text_layer_is_used_without_ocr(monkeypatch):
    engine = FakeEngine([])
    use_engine(monkeypatch, engine)
    monkeypatch.setattr(extract.shutil, "which", lambda n: "/usr/bin/pdftotext")
    monkeypatch.setattr(extract.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, stdout="Taksi Kota Biru\nTotal Rp 230.000\nTanggal 03-10-2026\n"))
    d = RapidOCRExtractor().extract(Path("x.pdf"))
    assert not d.error and not engine.calls
    assert d.fields["amount"].source == "pdf_text"


def test_scanned_pdf_is_rendered_and_read(monkeypatch):
    engine = FakeEngine([["TAKSI KOTA BIRU", "Tanggal 03-10-2026"], ["TOTAL", "Rp 230.000"]])
    use_engine(monkeypatch, engine)
    monkeypatch.setattr(extract.shutil, "which", lambda n: None)
    seen = {}

    def convert(path, **kw):
        seen.update(kw)
        return [Image.new("RGB", (4, 3), (255, 0, 0)), Image.new("RGB", (4, 3), "white")]

    fake_pdf2image(monkeypatch, convert)
    d = RapidOCRExtractor().extract(Path("scan.pdf"))
    assert not d.error
    assert seen["first_page"] == 1 and seen["last_page"] == 2 and seen["dpi"] == 200
    assert "TAKSI KOTA BIRU" in d.text and "Rp 230.000" in d.text
    assert d.fields["amount"].value == 230000 and d.fields["amount"].source == "ocr"
    assert len(engine.calls) == 2
    first = engine.calls[0]
    assert isinstance(first, np.ndarray) and first.shape == (3, 4, 3)
    assert tuple(first[0, 0]) == (0, 0, 255)  # RapidOCR reads arrays as BGR: red arrives as B=0, G=0, R=255


def test_render_error_gives_empty_card(monkeypatch):
    use_engine(monkeypatch, FakeEngine([]))
    monkeypatch.setattr(extract.shutil, "which", lambda n: None)

    def boom(*a, **k):
        raise RuntimeError("render failed")

    fake_pdf2image(monkeypatch, boom)
    d = RapidOCRExtractor().extract(Path("scan.pdf"))
    assert d.error and "RuntimeError" in d.error
    assert d.fields["doc_type"].value == "other"
