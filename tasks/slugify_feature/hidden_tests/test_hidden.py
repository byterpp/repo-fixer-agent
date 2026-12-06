from text_utils import slugify

def test_polish():
    assert slugify("Zażółć gęślą jaźń") == "zazolc-gesla-jazn"
    assert slugify("Łódź i Kraków") == "lodz-i-krakow"

def test_other_accents():
    assert slugify("Café crème brûlée") == "cafe-creme-brulee"
    assert slugify("Ångström über naïve") == "angstrom-uber-naive"


def test_separators():
    assert slugify("  C++ & Python: 2026 edition!!  ") == "c-python-2026-edition"

def test_max_length_word_boundary():
    assert slugify("one two three four", max_length=9) == "one-two"
    assert len(slugify("x" * 50, max_length=10)) <= 10
