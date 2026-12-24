from app.routes.student import _answers_match


def test_answers_ignore_case_and_spaces():
    assert _answers_match("ДА", "да")
    assert _answers_match("  да   нет  ", "да нет")


def test_answers_ignore_text_punctuation():
    assert _answers_match("да, нет", "да нет")
    assert _answers_match("нет.", "нет")
    assert _answers_match('"слово"', '«слово»')


def test_answers_normalize_yo():
    assert _answers_match("еж", "ёж")


def test_answers_normalize_decimal_separator():
    assert _answers_match("1,5", "1.5")
    assert _answers_match("-2,25", "-2.25")


def test_answers_number_order_matters():
    assert not _answers_match("3 1 2", "1 2 3")


def test_answers_detect_mismatch():
    assert not _answers_match("да", "нет")
