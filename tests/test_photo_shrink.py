"""Photos are shrunk before OCR, so a phone photo fits in the small container (ADR 0020)."""
import pytest
from PIL import Image

import reimburse_web.app  # noqa: F401  (first: upload_flow and app import each other)
from reimburse_web import upload_flow
from reimburse_web.extract import OCR_MAX_PIXELS, OCR_MAX_SIDE_PX, RapidOCRExtractor, load_photo


@pytest.mark.parametrize("name", ["p.jpg", "p.png"])
def test_large_photo_is_shrunk_and_keeps_its_shape(tmp_path, name):
    Image.new("RGB", (3000, 4000), "white").save(tmp_path / name)
    w, h = load_photo(tmp_path / name).size
    assert 0.95 * OCR_MAX_PIXELS < w * h <= OCR_MAX_PIXELS
    assert w / h == pytest.approx(3 / 4, abs=0.01)


def test_long_receipt_keeps_the_full_side(tmp_path):
    Image.new("RGB", (1000, 4000), "white").save(tmp_path / "p.png")
    assert load_photo(tmp_path / "p.png").size == (500, OCR_MAX_SIDE_PX)


def test_small_photo_is_not_enlarged(tmp_path):
    Image.new("RGB", (640, 900), "white").save(tmp_path / "p.jpg")
    assert load_photo(tmp_path / "p.jpg").size == (640, 900)


def test_sideways_phone_photo_is_turned_upright(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways, shown rotated by 90 degrees
    Image.new("RGB", (4000, 3000), "white").save(tmp_path / "p.jpg", exif=exif)
    w, h = load_photo(tmp_path / "p.jpg").size
    assert w < h


def test_palette_image_is_converted(tmp_path):
    Image.new("P", (100, 100)).save(tmp_path / "p.png")
    assert load_photo(tmp_path / "p.png").mode == "RGB"


def test_rapidocr_gets_the_shrunk_photo(tmp_path, monkeypatch):
    seen = []

    class Result:
        txts = None

    monkeypatch.setattr(RapidOCRExtractor, "_engine", lambda img: seen.append(img.size) or Result())
    Image.new("RGB", (3000, 4000), "white").save(tmp_path / "p.jpg")
    RapidOCRExtractor().extract(tmp_path / "p.jpg")
    assert len(seen) == 1 and seen[0][0] * seen[0][1] <= OCR_MAX_PIXELS


def test_one_extraction_at_a_time():
    assert upload_flow._EXTRACT_SLOTS._value == 1
