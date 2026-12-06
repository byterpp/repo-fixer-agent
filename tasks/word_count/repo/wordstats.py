from collections import Counter


def top_words(text, n=3):
    counts = Counter(text.split())
    return counts.most_common(n)
