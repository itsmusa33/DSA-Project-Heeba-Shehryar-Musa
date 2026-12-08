import numpy as np
from semantic import normalize, build_word_to_row, expand

#Seven words with tiny 2-number vectors. Their cosine similarity to "zombie" is about:
#zombies .99, undead .94, the .87, rare .77, common .71, far 0.
WORDS = ["zombie", "zombies", "undead", "the", "rare", "common", "far"]
RAW = np.array([[1, 0], [0.9, 0.1], [0.8, 0.3], [0.7, 0.4], [0.6, 0.5], [0.5, 0.5], [0, 1]], dtype=np.float32)
UNIT = normalize(RAW)
ROW = build_word_to_row(WORDS)
LEXICON = {w: i for i, w in enumerate(WORDS)}
#Games containing each word (by word id). undead is in only 2 games and common is in 900 of 1000.
DOC_FREQ = {1: 50, 2: 2, 3: 900, 4: 40, 5: 900, 6: 30}

def names(result):
    return [w for w, weight in result]

def test_typed_word_first_at_full_weight():
    assert expand("zombie", WORDS, UNIT, ROW)[0] == ("zombie", 1.0)

def test_word_without_vector_is_kept_alone():
    assert expand("qwerty", WORDS, UNIT, ROW) == [("qwerty", 1.0)]

def test_at_most_three_neighbors():
    assert len(expand("zombie", WORDS, UNIT, ROW)) == 4

def test_neighbors_weigh_less_than_typed_word():
    result = expand("zombie", WORDS, UNIT, ROW)
    assert all(weight < 0.5 for w, weight in result[1:])

def test_without_filters_best_neighbors_come_first():
    assert names(expand("zombie", WORDS, UNIT, ROW)) == ["zombie", "zombies", "undead", "the"]

def test_stopwords_are_skipped():
    result = expand("zombie", WORDS, UNIT, ROW, stopwords={"the"})
    assert "the" not in names(result)

def test_document_frequency_filter():
    #undead is too rare (2 games), common is in too many (900 > 20% of 1000), the is a stopword, far is below the score cutoff.
    result = expand("zombie", WORDS, UNIT, ROW, {"the"}, LEXICON, DOC_FREQ, 1000)
    assert names(result) == ["zombie", "zombies", "rare"]