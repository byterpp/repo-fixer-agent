from wordstats import top_words

def test_case_and_punctuation():
    assert top_words("Hello, world! hello", 2) == [("hello", 2), ("world", 1)]

def test_apostrophes_and_ties():
    text = "Don't stop. don't! Zebra apple"
    assert top_words(text, 3) == [("don't", 2), ("apple", 1), ("stop", 1)]
