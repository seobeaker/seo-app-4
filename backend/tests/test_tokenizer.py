from app.core.tokenizer import phrase_counts, stopwords, tokenize, words


def test_words_lowercase_letters_only_and_min_length():
    assert words("Don't BUY 3 dresses, a 2x-size! Café") == ["dont", "buy", "dresses", "size", "café"]


def test_two_token_sets():
    t = tokenize("The midi dress is the best dress.")
    assert t.all == ["the", "midi", "dress", "is", "the", "best", "dress"]
    assert t.content == ["midi", "dress", "best", "dress"]
    assert t.word_count == 7 and t.unique_count == 5


def test_phrases_stay_inside_sentences_and_trim_stop_words():
    t = tokenize("Add to cart now. Cart full. Add to cart now.")
    tri = phrase_counts(t, 3)
    assert tri["add to cart"] == 2
    assert "cart now cart" not in tri  # never across a sentence break
    assert all(p.split()[0] not in stopwords() and p.split()[-1] not in stopwords() for p in tri)
