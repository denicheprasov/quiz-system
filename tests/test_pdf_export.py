from PIL import Image as PILImage

from app.services import pdf_export


class _Task:
    def __init__(self, text="Текст задания", image_url=None, file_url=None, table_data=None):
        self.text = text
        self.image_url = image_url
        self.file_url = file_url
        self.table_data = table_data


class _VariantTask:
    def __init__(self, order_number, task):
        self.order_number = order_number
        self.task = task


def _make_png(path, size=(60, 40), color=(200, 30, 30)):
    PILImage.new("RGB", size, color).save(str(path), format="PNG")


def test_image_is_embedded_in_pdf(tmp_path):
    image_path = tmp_path / "pic.png"
    _make_png(image_path)

    task = _Task(text="Задание с картинкой", image_url=str(image_path))
    pdf = pdf_export.build_variant_pdf("Вариант", [_VariantTask(1, task)])

    assert pdf[:5] == b"%PDF-"
    assert b"/Subtype /Image" in pdf or b"/Subtype/Image" in pdf


def test_pdf_without_tasks_is_valid():
    pdf = pdf_export.build_variant_pdf("Пустой вариант", [])
    assert pdf[:5] == b"%PDF-"


def test_pdf_handles_missing_task():
    pdf = pdf_export.build_variant_pdf("Вариант", [_VariantTask(1, None)])
    assert pdf[:5] == b"%PDF-"


def _empty_cmaps():
    return {"cmap": {}, "fallback_cmap": {}, "fallback": "FB"}


def test_rich_text_keeps_subscript_tags():
    out = pdf_export._rich_text("F<sub>1</sub> и F<sub>2</sub>", _empty_cmaps())
    assert out == "F<sub>1</sub> и F<sub>2</sub>"


def test_rich_text_escapes_unsafe_tags():
    out = pdf_export._rich_text("<script>alert(1)</script>", _empty_cmaps())
    assert "<script>" not in out
    assert "&lt;script&gt;" in out


def test_rich_text_decodes_html_entities():
    out = pdf_export._rich_text("(x &notin; A) &lt; 10 &amp; y", _empty_cmaps())
    assert out == "(x ∉ A) &lt; 10 &amp; y"


def test_rich_text_does_not_treat_encoded_tags_as_markup():
    out = pdf_export._rich_text("&lt;sub&gt;1&lt;/sub&gt;", _empty_cmaps())
    assert out == "&lt;sub&gt;1&lt;/sub&gt;"


def test_apply_fallback_wraps_missing_glyphs():
    fonts = {
        "cmap": {ord("A"): 1, ord("B"): 2},
        "fallback_cmap": {ord("A"): 1, ord("B"): 2, ord("Ω"): 3},
        "fallback": "FB",
    }
    assert pdf_export._apply_fallback("AΩB", fonts) == 'A<font name="FB">Ω</font>B'


def test_pdf_with_math_symbols_builds():
    task = _Task(text="F<sub>1</sub> = (w → z) ∧ ¬x ≡ y, x ∈ A ∨ B")
    pdf = pdf_export.build_variant_pdf("Формулы", [_VariantTask(1, task)])
    assert pdf[:5] == b"%PDF-"


def test_pdf_with_html_entities_builds():
    task = _Task(text="(x &notin; A) → ((x &in; Q) ≡ (x &in; P)), n &lt; 10")
    pdf = pdf_export.build_variant_pdf("Вариант 15", [_VariantTask(1, task)])
    assert pdf[:5] == b"%PDF-"
