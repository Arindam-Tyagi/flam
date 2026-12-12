import unicodedata

from pipeline.normalize import comparison_key, normalize_text


def test_invisible_chars_removed_and_whitespace_tidied():
    text = "\ufeffनमस्ते\u200b  दुनिया\u00a0\t!\r\n\r\n\r\n\r\nदूसरी   पंक्ति  "
    assert normalize_text(text) == "नमस्ते दुनिया !\n\nदूसरी पंक्ति"


def test_poem_newlines_are_kept():
    poem = "बुरा जो देखन मैं चला,\nबुरा न मिलिया कोय।"
    assert normalize_text(poem) == poem


def test_nfc_makes_nukta_forms_equal():
    precomposed = "\u0958"          # क़ as one code point
    decomposed = "\u0915\u093c"     # क + nukta
    assert normalize_text(precomposed) == normalize_text(decomposed)
    assert normalize_text(decomposed) == unicodedata.normalize("NFC", decomposed)


def test_zwj_kept_in_text_but_ignored_in_key():
    with_zwj = "क्\u200dष"
    assert "\u200d" in normalize_text(with_zwj)
    assert comparison_key(normalize_text(with_zwj)) == comparison_key("क्ष")


def test_comparison_key_digits_case_punctuation_danda():
    a = comparison_key(normalize_text("Delhi में २०२३ में बारिश हुई।"))
    b = comparison_key(normalize_text("delhi में 2023 में बारिश हुई |"))
    assert a == b == "delhi में 2023 में बारिश हुई"
