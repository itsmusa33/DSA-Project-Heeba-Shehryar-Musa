#This file tests the document frequency and the single word and multi word search.
#It uses a tiny hand made index, so every expected answer can be worked out by hand.
#It also checks that searching with barrels gives the same answers as searching with the whole inverted index.

import os
import sys
import tempfile

#Making sure the imports work even if the tests are started from another folder.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import barrels
from lexicon import save_lexicon
from inverted_index import save_inverted_index
from barrels import split_into_barrels, save_barrels
from document_frequency import (build_document_frequency, save_document_frequency,
                                load_document_frequency, get_document_frequency,
                                load_or_build_document_frequency)
from search import SearchEngine, get_query_words, intersect_postings


#Three small games with known words and posting lists.
#The entries have the format [app_id, title_count, body_count].
def make_test_index(folder, with_barrels=False):
    #The barrel file remembers loaded barrels, so clearing the caches stops one test from affecting another.
    barrels._barrel_cache.clear()
    barrels._meta_cache.clear()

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

    if with_barrels:
        #Only 4 barrels are needed for this very small test index.
        save_barrels(split_into_barrels(inverted_index, 4), os.path.join(folder, "barrels"))

    return lexicon, inverted_index


#query cleaning

def test_query_words_cleaning_and_duplicates():
    assert get_query_words("  Space, FARM!! Space ") == ["space", "farm"]
    assert get_query_words("") == []
    assert get_query_words("!!! ???") == []


#posting list intersection

def test_intersect_basic():
    a = [[10, 1, 2], [30, 1, 1], [50, 0, 1]]
    b = [[20, 1, 1], [30, 1, 2], [50, 1, 2]]
    assert intersect_postings(a, b) == [[30, 2, 3], [50, 1, 3]]


def test_intersect_edge_cases():
    a = [[10, 1, 1], [20, 1, 1]]
    assert intersect_postings(a, [[30, 1, 1], [40, 1, 1]]) == []
    assert intersect_postings(a, []) == []
    assert intersect_postings([], a) == []
    assert intersect_postings([], []) == []
    assert intersect_postings(a, a) == [[10, 2, 2], [20, 2, 2]]


def test_intersect_does_not_change_inputs():
    a = [[10, 1, 2], [30, 1, 1]]
    b = [[20, 1, 1], [30, 1, 2]]
    intersect_postings(a, b)
    assert a == [[10, 1, 2], [30, 1, 1]]
    assert b == [[20, 1, 1], [30, 1, 2]]


#document frequency

def test_document_frequency_values():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        assert engine.document_frequency_of("space") == 3
        assert engine.document_frequency_of("farm") == 3
        assert engine.document_frequency_of("miner") == 1
        assert engine.document_frequency_of("SPACE!") == 3
        assert engine.document_frequency_of("dragon") == 0
        assert engine.document_frequency_of("space farm") == 0
        assert engine.document_frequency_of("") == 0


def test_document_frequency_equals_list_length():
    with tempfile.TemporaryDirectory() as folder:
        lexicon, inverted_index = make_test_index(folder)
        engine = SearchEngine(folder)
        for word, word_id in lexicon.items():
            assert get_document_frequency(word, lexicon, engine.document_frequency) == len(inverted_index[word_id])


def test_document_frequency_round_trip():
    document_frequency = build_document_frequency({
        0: [[10, 1, 1], [20, 1, 1]],
        5: [[30, 2, 0]],
    })
    assert document_frequency == {0: 2, 5: 1}

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "document_frequency.json")
        save_document_frequency(document_frequency, path)
        assert load_document_frequency(path) == {0: 2, 5: 1}


def test_load_or_build_creates_the_file_once():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        path = os.path.join(folder, "document_frequency.json")
        assert not os.path.exists(path)
        built = load_or_build_document_frequency(folder)
        assert os.path.exists(path)
        assert load_or_build_document_frequency(folder) == built


def test_load_or_build_missing_index():
    with tempfile.TemporaryDirectory() as folder:
        try:
            load_or_build_document_frequency(folder)
        except FileNotFoundError:
            return
        assert False, "expected a FileNotFoundError when there is no inverted index"


#single word search

def test_single_word_search():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        assert engine.search("space") == [[10, 1, 2], [30, 1, 1], [50, 0, 1]]
        assert engine.search("miner") == [[10, 1, 0]]


def test_single_word_search_cleaning_and_unknown():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        expected = [[10, 1, 2], [30, 1, 1], [50, 0, 1]]
        assert engine.search_single_word("SPACE") == expected
        assert engine.search_single_word("Space!!") == expected
        assert engine.search_single_word("dragon") == []
        assert engine.search_single_word("") == []
        assert engine.search_single_word("space farm") == []


#multi word search

def test_multi_word_search_needs_all_words():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        expected = [[30, 2, 3], [50, 1, 3]]
        assert engine.search_multiple_words("space farm") == expected
        assert engine.search_multiple_words("farm space") == expected
        assert engine.search_multiple_words("space miner") == [[10, 2, 2]]
        assert engine.search_multiple_words("space dragon") == []


def test_multi_word_search_order_and_duplicates_do_not_matter():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        expected = [[30, 2, 3], [50, 1, 3]]
        assert engine.search("farm space") == expected
        assert engine.search("SPACE, Farm!") == expected
        assert engine.search("space farm space farm") == expected


def test_search_chooses_the_right_kind():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        assert engine.search("space") == engine.search_single_word("space")
        assert engine.search("space farm") == engine.search_multiple_words("space farm")
        assert engine.search("space space") == [[10, 1, 2], [30, 1, 1], [50, 0, 1]]
        assert engine.search("") == []
        assert engine.search("!!! ???") == []


#result checks

def test_results_sorted_by_app_id_and_unique():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        for query in ["space", "farm", "space farm", "farm space"]:
            app_ids = [entry[0] for entry in engine.search(query)]
            assert app_ids == sorted(set(app_ids))


def test_changing_a_result_does_not_damage_the_index():
    with tempfile.TemporaryDirectory() as folder:
        make_test_index(folder)
        engine = SearchEngine(folder)
        result = engine.search("space")
        result.reverse()
        result[0][1] = 999
        assert engine.search("space") == [[10, 1, 2], [30, 1, 1], [50, 0, 1]]

        result = engine.search("space farm")
        result.clear()
        assert engine.search("space farm") == [[30, 2, 3], [50, 1, 3]]


#barrels

def test_search_with_barrels_gives_the_same_answers():
    with tempfile.TemporaryDirectory() as folder_plain, tempfile.TemporaryDirectory() as folder_barrels:
        make_test_index(folder_plain)
        make_test_index(folder_barrels, with_barrels=True)
        plain = SearchEngine(folder_plain)
        with_barrels = SearchEngine(folder_barrels)
        assert plain.barrels_folder is None
        assert with_barrels.barrels_folder is not None

        for query in ["space", "farm", "miner", "dragon", "space farm", "farm space", "space miner", ""]:
            assert with_barrels.search(query) == plain.search(query)


#Simple runner so the file also works without pytest.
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
