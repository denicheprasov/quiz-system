"""Страховка от регрессии: в вынесенных статических скриптах не должно быть
серверных шаблонных конструкций — там они не выполняются и попадают в URL как есть.
"""

import glob
import os

TEMPLATE_MARKERS = ("{{", "{%", "{#")


def test_static_js_has_no_template_placeholders():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = glob.glob(os.path.join(root, "app", "static", "js", "*.js"))
    assert files, "не найдено файлов статических скриптов"

    for path in files:
        text = open(path, encoding="utf-8").read()
        for marker in TEMPLATE_MARKERS:
            assert marker not in text, (
                f"{os.path.basename(path)} содержит шаблонную конструкцию '{marker}': "
                "значение нужно передавать через window.* из шаблона"
            )
