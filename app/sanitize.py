from typing import Optional

import nh3

# Теги, которые осмысленно встречаются в текстах заданий (формулы, индексы).
ALLOWED_TAGS = {
    "br", "sup", "sub", "b", "i", "u", "strong", "em", "p", "pre", "span",
}

# Атрибуты не нужны: классы/стили навешивает фронтенд.
ALLOWED_ATTRIBUTES: dict = {}

ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}


def clean_html(value: Optional[str]) -> Optional[str]:
    """Убирает из строки опасный HTML, оставляя разрешённые теги."""
    if value is None:
        return None
    return nh3.clean(
        value,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
    )
