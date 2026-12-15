#Tests for ranking.py: title boost, IDF rarity, metadata signals, semantic OR-groups, and sorting.

import os
import sys
from datetime import date
import numpy as np

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.append(_here)

from ranking import rank_query, compute_metadata_score


#Small in-memory stub matching SearchEngine's interface (lexicon, document_frequency, get_postings).
class FakeEngine:
    def __init__(self, lexicon, postings):
        self.lexicon = lexicon
        self.postings = postings
        self.document_frequency = {wid: len(plist) for wid, plist in postings.items()}

    def get_postings(self, word_id):
        return self.postings.get(word_id, [])


def test_title_match_beats_body_match():
    lexicon = {"zombie": 1}
    #Game 10 has "zombie" in the title; Game 20 has "zombie" once in the body.
    postings = {1: [[10, 1, 0], [20, 0, 1]]}
    engine = FakeEngine(lexicon, postings)

    same_meta = {
        "release_date": "2023-01-01",
        "positive_ratio": 0.85,
        "review_count": 500,
        "recommendations": 400,
        "peak_ccu": 100,
    }
    metadata = {10: same_meta, 20: same_meta}

    results = rank_query("zombie", engine, metadata, mode="keyword", today=date(2025, 1, 1))
    assert [r["app_id"] for r in results] == [10, 20], f"Expected title match first, got {results}"


def test_metadata_breaks_ties_for_better_game():
    lexicon = {"space": 1}
    #Both games have identical text matches.
    postings = {1: [[1, 1, 1], [2, 1, 1]]}
    engine = FakeEngine(lexicon, postings)

    metadata = {
        1: {
            "release_date": "2012-01-01",
            "positive_ratio": 0.40,
            "review_count": 20,
            "recommendations": 5,
            "peak_ccu": 2,
        },
        2: {
            "release_date": "2024-06-01",
            "positive_ratio": 0.95,
            "review_count": 50000,
            "recommendations": 45000,
            "peak_ccu": 25000,
        },
    }

    results = rank_query("space", engine, metadata, mode="keyword", today=date(2025, 1, 1))
    assert [r["app_id"] for r in results] == [2, 1], f"Expected higher-rated/newer game first, got {results}"
    assert compute_metadata_score(metadata[2]) > compute_metadata_score(metadata[1])


def test_semantic_group_or_and_multiword_and():
    #Make sure "zombie survival" matches Game 2 even though it says "undead" + "survival",
    #while Game 1 (exact "zombie" + "survival") still ranks higher.
    lexicon = {"zombie": 1, "undead": 2, "survival": 3}
    #Give "undead" at least 5 docs so semantic.expand's MIN_DOC_FREQ filter keeps it.
    postings = {
        1: [[1, 1, 1]],
        2: [[2, 1, 1], [100, 0, 1], [101, 0, 1], [102, 0, 1], [103, 0, 1]],
        3: [[1, 1, 1], [2, 1, 1]],
    }
    engine = FakeEngine(lexicon, postings)

    #Tiny 2D unit vectors where "zombie" and "undead" are very close (> 0.7 cosine similarity).
    words = ["zombie", "undead", "survival"]
    unit = np.array([
        [1.0, 0.0],
        [0.95, 0.31225],
        [0.0, 1.0],
    ], dtype=np.float32)
    word_to_row = {w: i for i, w in enumerate(words)}
    semantic_resources = (words, unit, word_to_row)

    #Provide enough dummy metadata entries so undead (5 games) stays under MAX_DOC_SHARE (20%).
    base_meta = {
        "release_date": "2023-01-01",
        "positive_ratio": 0.85,
        "review_count": 1000,
        "recommendations": 800,
        "peak_ccu": 500,
    }
    metadata = {i: base_meta for i in range(1, 50)}

    results = rank_query(
        "zombie survival",
        engine,
        metadata,
        semantic_resources=semantic_resources,
        mode="hybrid",
        today=date(2025, 1, 1),
    )
    assert [r["app_id"] for r in results] == [1, 2], f"Expected exact match then semantic match, got {results}"
    assert results[0]["match_type"] == "exact"
    assert results[1]["match_type"] == "exact_and_semantic"


def test_sort_options():
    lexicon = {"rpg": 1}
    postings = {1: [[1, 2, 0], [2, 1, 0]]}
    engine = FakeEngine(lexicon, postings)
    metadata = {
        1: {"release_date": "2018-01-01", "positive_ratio": 0.70, "review_count": 100, "recommendations": 80, "peak_ccu": 50},
        2: {"release_date": "2024-05-01", "positive_ratio": 0.96, "review_count": 9000, "recommendations": 8000, "peak_ccu": 4000},
    }

    by_date = rank_query("rpg", engine, metadata, mode="keyword", sort_by="release_date")
    assert by_date[0]["app_id"] == 2

    by_ccu = rank_query("rpg", engine, metadata, mode="keyword", sort_by="peak_ccu")
    assert by_ccu[0]["app_id"] == 2


if __name__ == "__main__":
    test_title_match_beats_body_match()
    test_metadata_breaks_ties_for_better_game()
    test_semantic_group_or_and_multiword_and()
    test_sort_options()
    print("All ranking tests passed.")
