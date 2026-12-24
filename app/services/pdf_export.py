"""Серверная генерация PDF варианта (версия без правильных ответов).

Кириллица требует TTF-шрифта, поэтому шрифт подбирается из системных
(Windows/Linux/macOS) или задаётся через переменную окружения PDF_FONT_PATH.
Изображения заданий могут быть внешними URL (например, kpolyakov.spb.ru)
или локальными путями ``/uploads/...``.
"""

import html
import io
import os
import re
from functools import lru_cache

import httpx
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UPLOAD_DIR = os.path.join(PROJECT_ROOT, "uploads")

_WINDOWS_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _env_font(name: str) -> str:
    return os.environ.get(name, "").strip()


_REGULAR_CANDIDATES = [
    r"%s\arial.ttf" % _WINDOWS_FONTS,
    r"%s\segoeui.ttf" % _WINDOWS_FONTS,
    r"%s\tahoma.ttf" % _WINDOWS_FONTS,
    r"%s\verdana.ttf" % _WINDOWS_FONTS,
    r"%s\DejaVuSans.ttf" % _WINDOWS_FONTS,
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Verdana.ttf",
]

_BOLD_CANDIDATES = [
    r"%s\arialbd.ttf" % _WINDOWS_FONTS,
    r"%s\segoeuib.ttf" % _WINDOWS_FONTS,
    r"%s\tahomabd.ttf" % _WINDOWS_FONTS,
    r"%s\verdanab.ttf" % _WINDOWS_FONTS,
    r"%s\DejaVuSans-Bold.ttf" % _WINDOWS_FONTS,
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]

_MONO_CANDIDATES = [
    r"%s\consola.ttf" % _WINDOWS_FONTS,
    r"%s\cour.ttf" % _WINDOWS_FONTS,
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
    "/Library/Fonts/Courier New.ttf",
]

# Шрифт для символов, которых нет в основном шрифте (логические операторы,
# стрелки, знаки множеств и т.п.). DejaVu/Lucida покрывают их.
_FALLBACK_CANDIDATES = [
    (r"%s\DejaVuSans.ttf" % _WINDOWS_FONTS, 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 0),
    ("/usr/share/fonts/truetype/freefont/FreeSans.ttf", 0),
    (r"%s\l_10646.ttf" % _WINDOWS_FONTS, 0),  # Lucida Sans Unicode
    (r"%s\cambria.ttc" % _WINDOWS_FONTS, 0),
    (r"%s\seguisym.ttf" % _WINDOWS_FONTS, 0),  # Segoe UI Symbol (только символы)
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 0),
]

# Символы, которые обязательно должны быть в fallback-шрифте
# (логика, множества, неравенства, стрелки — типичные для ЕГЭ по информатике).
_FALLBACK_PROBE = "∧∨∈∉≡→≤≥≠∪∩⊆⊂∅ℝℤ×÷−∞∀∃"

_FONTS = None


def _candidate_specs(candidates):
    for item in candidates:
        if isinstance(item, tuple):
            path, index = item
        else:
            path, index = item, 0
        if path and os.path.isfile(path):
            yield path, index


def _probe_face(path: str, index: int = 0):
    try:
        return TTFont("_probe", path, subfontIndex=index).face
    except Exception:
        return None


def _first_font(candidates, required_chars="", require_cyrillic=False):
    for path, index in _candidate_specs(candidates):
        face = _probe_face(path, index)
        if face is None:
            continue
        cmap = face.charToGlyph
        if require_cyrillic and any(cmap.get(ord(ch)) is None for ch in "АЯЁё"):
            continue
        if required_chars and any(cmap.get(ord(ch)) is None for ch in required_chars):
            continue
        return path, index
    return None


def _register(name: str, spec) -> TTFont:
    path, index = spec
    font = TTFont(name, path, subfontIndex=index)
    pdfmetrics.registerFont(font)
    return font


def _ensure_fonts() -> dict:
    """Подобрать и зарегистрировать шрифты. Результат кэшируется.

    Основной шрифт обязан поддерживать кириллицу. Дополнительно регистрируется
    fallback-шрифт с математическими символами (∧, ∨, ∈ и т.п.), которых нет в
    стандартных Arial/Segoe UI.
    """
    global _FONTS
    if _FONTS is not None:
        return _FONTS

    override = _env_font("PDF_FONT_PATH")
    regular = None
    if override and os.path.isfile(override):
        face = _probe_face(override)
        if face is not None and all(face.charToGlyph.get(ord(ch)) is not None for ch in "АЯЁё"):
            regular = (override, 0)
    if regular is None:
        regular = _first_font(_REGULAR_CANDIDATES, require_cyrillic=True)
    if regular is None:
        raise RuntimeError(
            "Не найден TTF-шрифт с поддержкой кириллицы. "
            "Укажите путь к шрифту в переменной окружения PDF_FONT_PATH."
        )

    bold = _first_font(_BOLD_CANDIDATES, require_cyrillic=True) or regular
    mono = _first_font(_MONO_CANDIDATES, require_cyrillic=True) or regular

    fallback_override = _env_font("PDF_FALLBACK_FONT")
    fallback = None
    if fallback_override and os.path.isfile(fallback_override):
        face = _probe_face(fallback_override)
        if face is not None and all(face.charToGlyph.get(ord(ch)) is not None for ch in _FALLBACK_PROBE):
            fallback = (fallback_override, 0)
    if fallback is None:
        fallback = _first_font(_FALLBACK_CANDIDATES, required_chars=_FALLBACK_PROBE)
    if fallback is None:
        fallback = regular

    regular_font = _register("VariantFont", regular)
    _register("VariantFont-Bold", bold)
    _register("VariantFont-Mono", mono)
    fallback_font = _register("VariantFont-Fallback", fallback)
    pdfmetrics.registerFontFamily(
        "VariantFont",
        normal="VariantFont",
        bold="VariantFont-Bold",
        italic="VariantFont",
        boldItalic="VariantFont-Bold",
    )
    _FONTS = {
        "regular": "VariantFont",
        "bold": "VariantFont-Bold",
        "mono": "VariantFont-Mono",
        "fallback": "VariantFont-Fallback",
        "cmap": regular_font.face.charToGlyph,
        "fallback_cmap": fallback_font.face.charToGlyph,
    }
    return _FONTS


@lru_cache(maxsize=256)
def _fetch_bytes(url: str) -> bytes:
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        response = client.get(url, headers={"User-Agent": "QuizApp/1.0"})
        response.raise_for_status()
        return response.content


def _split_urls(value) -> list:
    if not value:
        return []
    return [part.strip() for part in str(value).split("\n") if part.strip()]


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# Разметка, которую понимает и браузер, и reportlab. В исходном тексте она
# хранится «как есть» (например, F<sub>1</sub>), поэтому до декодирования
# HTML-сущностей заменяем её на служебные токены, а после экранирования
# возвращаем уже в виде тегов reportlab (sub -> sub, sup -> super).
_TAG_RE = re.compile(r"<\s*(/?)\s*(sub|sup|b|i|br)\s*/?\s*>", re.IGNORECASE)
_TAG_TOKENS = {
    "sub": ("\x01", "\x02"),
    "sup": ("\x03", "\x04"),
    "b": ("\x05", "\x06"),
    "i": ("\x07", "\x08"),
    "br": ("\x09", ""),
}
_TOKEN_TO_TAG = [
    ("\x01", "<sub>"),
    ("\x02", "</sub>"),
    ("\x03", "<super>"),
    ("\x04", "</super>"),
    ("\x05", "<b>"),
    ("\x06", "</b>"),
    ("\x07", "<i>"),
    ("\x08", "</i>"),
    ("\x09", "<br/>"),
]


def _protect_tags(text: str) -> str:
    def replace(match):
        closing = bool(match.group(1))
        opening_token, closing_token = _TAG_TOKENS[match.group(2).lower()]
        return closing_token if closing else opening_token

    return _TAG_RE.sub(replace, text)


def _restore_tags(text: str) -> str:
    for token, tag in _TOKEN_TO_TAG:
        text = text.replace(token, tag)
    return text


def _apply_fallback(segment: str, fonts: dict) -> str:
    """Обернуть символы, отсутствующие в основном шрифте, в fallback-шрифт.

    reportlab не умеет автоматический подбор шрифта на символ, поэтому
    заменяем отсутствующие глифы тегом ``<font>`` с fallback-шрифтом.
    """
    primary = fonts["cmap"]
    fallback = fonts["fallback_cmap"]
    fallback_name = fonts["fallback"]

    out = []
    buffer = []
    inside = False
    for ch in segment:
        code = ord(ch)
        needs_fallback = primary.get(code) is None and fallback.get(code) is not None
        if needs_fallback and not inside:
            if buffer:
                out.append("".join(buffer))
                buffer = []
            out.append('<font name="%s">' % fallback_name)
            inside = True
        elif not needs_fallback and inside:
            out.append("".join(buffer))
            buffer = []
            out.append("</font>")
            inside = False
        buffer.append(ch)
    if inside:
        out.append("".join(buffer))
        out.append("</font>")
    else:
        out.append("".join(buffer))
    return "".join(out)


def _rich_text(text: str, fonts: dict) -> str:
    """Привести текст задания к разметке, понятной reportlab.

    Порядок важен: сначала прячем настоящие теги, затем декодируем HTML-сущности
    (``&in;``, ``&notin;``, ``&lt;`` — как это делает браузер), затем экранируем
    и лишь потом возвращаем теги и подбираем fallback-шрифт для символов.
    """
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    protected = _protect_tags(normalized)
    decoded = html.unescape(protected)
    escaped = _esc(decoded)
    restored = _restore_tags(escaped)
    return "<br/>".join(_apply_fallback(line, fonts) for line in restored.split("\n"))


def _para_text(text: str, fonts: dict) -> str:
    return _rich_text(text, fonts)


def _read_image_bytes(url: str) -> bytes:
    if url.startswith("/uploads/"):
        name = os.path.basename(url.split("?", 1)[0])
        path = os.path.join(UPLOAD_DIR, name)
        with open(path, "rb") as handle:
            return handle.read()
    if url.startswith("http://") or url.startswith("https://"):
        return _fetch_bytes(url)
    with open(url, "rb") as handle:
        return handle.read()


def _image_flowable(url: str, max_width: float, max_height: float):
    try:
        data = _read_image_bytes(url)
        image = PILImage.open(io.BytesIO(data))
        image.load()

        # GIF/PNG могут быть в палитровом режиме или с прозрачностью. Для вставки
        # в PDF приводим к RGB, накладывая прозрачные пиксели на белый фон.
        if image.mode == "P":
            image = image.convert("RGBA")
        if image.mode in ("RGBA", "LA"):
            background = PILImage.new("RGB", image.size, (255, 255, 255))
            background.paste(image, mask=image.split()[-1])
            image = background
        elif image.mode not in ("RGB", "L"):
            image = image.convert("RGB")

        width, height = image.size
        if not width or not height:
            return None

        # reportlab 5.x принимает только путь или файловый объект с .read(),
        # поэтому перекодируем изображение в PNG-поток.
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)

        scale = min(max_width / width, max_height / height, 1.0)
        return Image(buffer, width=width * scale, height=height * scale, lazy=0)
    except Exception:
        return None


def build_variant_pdf(title: str, variant_tasks, subtitle: str = None) -> bytes:
    """Собрать PDF варианта без правильных ответов. ``variant_tasks`` —
    список объектов VariantTask с заполненным отношением ``task``."""
    fonts = _ensure_fonts()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=title or "Вариант",
        author="Quiz App",
    )

    title_style = ParagraphStyle(
        "VariantTitle",
        fontName=fonts["bold"],
        fontSize=16,
        leading=20,
        alignment=TA_CENTER,
        spaceAfter=2,
    )
    subtitle_style = ParagraphStyle(
        "VariantSubtitle",
        fontName=fonts["regular"],
        fontSize=9,
        leading=12,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#666666"),
        spaceAfter=10,
    )
    task_number_style = ParagraphStyle(
        "TaskNumber",
        fontName=fonts["bold"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#1f3a8a"),
        spaceBefore=8,
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "TaskBody",
        fontName=fonts["regular"],
        fontSize=10.5,
        leading=15,
        spaceAfter=3,
    )
    answer_style = ParagraphStyle(
        "AnswerLine",
        fontName=fonts["regular"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#777777"),
        spaceBefore=2,
    )
    link_style = ParagraphStyle(
        "FileLink",
        fontName=fonts["regular"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#0d6efd"),
        wordWrap="CJK",
        spaceBefore=2,
    )
    pre_style = ParagraphStyle(
        "TableData",
        fontName=fonts["mono"],
        fontSize=8.5,
        leading=11,
        backColor=colors.HexColor("#f5f5f5"),
        borderPadding=4,
        spaceBefore=3,
        spaceAfter=3,
    )

    story = [Paragraph(_rich_text(title or "Вариант", fonts), title_style)]
    if subtitle:
        story.append(Paragraph(_rich_text(subtitle, fonts), subtitle_style))
    else:
        story.append(Spacer(1, 6))

    max_image_width = document.width
    max_image_height = 180 * mm

    tasks = list(variant_tasks)
    if not tasks:
        story.append(Paragraph("В варианте нет заданий.", body_style))
    else:
        for variant_task in tasks:
            task = getattr(variant_task, "task", None)
            number = getattr(variant_task, "order_number", "?")
            heading = Paragraph("Задание %s" % number, task_number_style)

            if task is None:
                story.append(KeepTogether([heading, Paragraph("Задание не найдено в банке.", body_style)]))
                continue

            story.append(heading)
            text = task.text or ""
            if text:
                story.append(Paragraph(_para_text(text, fonts), body_style))

            for image_url in _split_urls(task.image_url):
                flowable = _image_flowable(image_url, max_image_width, max_image_height)
                if flowable is not None:
                    story.append(Spacer(1, 3))
                    story.append(flowable)

            if task.table_data:
                story.append(Preformatted(task.table_data, pre_style))

            for file_url in _split_urls(task.file_url):
                story.append(
                    Paragraph(
                        'Файл: <link href="%s">%s</link>' % (_esc(file_url), _esc(file_url)),
                        link_style,
                    )
                )

            story.append(Paragraph("Ответ: " + "_" * 40, answer_style))

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(fonts["regular"], 8)
        canvas.setFillColor(colors.HexColor("#999999"))
        canvas.drawCentredString(A4[0] / 2, 8 * mm, "Страница %d" % doc.page)
        canvas.restoreState()

    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
