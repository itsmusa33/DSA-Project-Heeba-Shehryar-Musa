import barrels
from barrels import split_into_barrels, save_barrels, load_barrel, get_postings

INV = {0: [[570, 0, 3]], 1: [[730, 1, 2]], 2: [[570, 0, 1]],
       3: [[730, 0, 5]], 4: [[100, 1, 1]]}

def fresh(tmp_path, n=3):
    #Clearing both caches so a barrel cached by an earlier test cannot give a false result.
    barrels._meta_cache.clear()
    barrels._barrel_cache.clear()
    folder = str(tmp_path / "barrels")
    save_barrels(split_into_barrels(INV, n), folder)
    return folder

def test_split_expected_output():
    assert split_into_barrels(INV, 3) == [
        {0: [[570, 0, 3]], 3: [[730, 0, 5]]},
        {1: [[730, 1, 2]], 4: [[100, 1, 1]]},
        {2: [[570, 0, 1]]}]

def test_split_barrels_are_separate_objects():
    b = split_into_barrels(INV, 3)
    assert b[0] is not b[1]

def test_split_every_word_in_modulo_barrel():
    b = split_into_barrels(INV, 3)
    assert all(w % 3 == i for i, barrel in enumerate(b) for w in barrel)

def test_split_empty_index():
    assert split_into_barrels({}, 3) == [{}, {}, {}]

def test_save_creates_files_and_meta(tmp_path):
    folder = fresh(tmp_path)
    for i in range(3):
        assert (tmp_path / "barrels" / f"barrel_{i}.json").exists()
    assert not (tmp_path / "barrels" / "barrel_3.json").exists()

def test_load_round_trip_with_integer_keys(tmp_path):
    folder = fresh(tmp_path)
    expected = split_into_barrels(INV, 3)
    for i in range(3):
        loaded = load_barrel(folder, i)
        assert loaded == expected[i]
        assert all(isinstance(k, int) for k in loaded)

def test_get_postings_matches_original(tmp_path):
    folder = fresh(tmp_path)
    for word_id, entries in INV.items():
        assert get_postings(word_id, folder) == entries

def test_get_postings_missing_word(tmp_path):
    folder = fresh(tmp_path)
    assert get_postings(99, folder) == []

def test_lru_cache_evicts_oldest(tmp_path):
    folder = fresh(tmp_path)
    old_limit = barrels.MAX_CACHED_BARRELS
    barrels.MAX_CACHED_BARRELS = 2
    try:
        for n in (0, 1, 2):
            barrels.get_barrel(folder, n)
        assert [k[1] for k in barrels._barrel_cache] == [1, 2]
    finally:
        barrels.MAX_CACHED_BARRELS = old_limit