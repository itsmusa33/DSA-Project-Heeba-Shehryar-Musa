# Initial tests for query cleaning, posting intersection, and keyword search.

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lexicon import save_lexicon
from inverted_index import save_inverted_index
from search import SearchEngine, get_query_words, intersect_postings


def make_test_index(folder):
    lexicon = {
        "space": 0,
        "farm": 1,
        "miner": 2,
    }

    inverted_index = {
        0: [[10, 1, 2], [30, 1, 1], [50, 0, 1]],
        1: [[20, 1, 1], [30, 1, 2], [50, 1, 2]],
        2: [[10, 1, 0]],
    }

    save_lexicon(lexicon, os.path.join(folder, "lexicon.json"))
    save_inverted_index(inverted_index, os.path.join(folder, "inverted_index.json"))


def test_query_words_cleaning_and_duplicates():
    assert get_query_words("  Space, FARM!! Space ") == ["space", "farm"]
    assert get_query_words("") == []
    assert get_query_words("!!! ???") == []


def test_intersect_postings():
    a = [[10, 1, 2], [30, 1, 1], [50, 0, 1]]
    b = [[20, 1, 1], [30, 1, 2], [50, 1, 2]]

    assert intersect_postings(a, b) == [[30, 2, 3], [50, 1, 3]]
    assert a == [[10, 1, 2], [30, 1, 1], [50, 0, 1]]
    assert b == [[20, 1, 1], [30, 1, 2], [50, 1, 2]]


def test_single_word_search():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)

        assert engine.search("space") == [
            [10, 1, 2], [30, 1, 1], [50, 0, 1]
        ]
        assert engine.search("miner") == [[10, 1, 0]]


def test_multi_word_search():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)

        expected = [[30, 2, 3], [50, 1, 3]]
        assert engine.search("space farm") == expected
        assert engine.search("farm space") == expected


def test_unknown_and_empty_queries():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)

        assert engine.search("dragon") == []
        assert engine.search("space dragon") == []
        assert engine.search("") == []
        assert engine.search("!!!") == []


if __name__ == "__main__":
    failed = 0
    for name, function in list(globals().items()):
        if name.startswith("test_"):
            try:
                function()
                print("PASS", name)
            except Exception as error:
                failed += 1
                print("FAIL", name, "->", repr(error))

    if failed:
        print("\n%d test(s) failed" % failed)
    else:
        print("\nAll tests passed")
