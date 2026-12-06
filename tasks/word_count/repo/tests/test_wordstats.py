from wordstats import top_words

def test_basic():
    assert top_words("a a b", 1) == [("a", 2)]
