import os
import json
import pytest
import barrels
from tokenizer import tokenize
from lexicon import build_lexicon_from_tokens, save_lexicon
from forward_index import build_forward_index_from_tokens
from inverted_index import build_inverted_index
from barrels import split_into_barrels, save_barrels, get_postings
from add_document import IndexState, add_document

GAMES = {1: ("Zombie Farm", "grow a zombie crop"),
         2: ("Space Race", "race in space"),
         3: ("Farm Life", "a calm farm game")}

def make_state(tmp_path):
    #Building a tiny real index from three hand-made games and saving it, the same way build_index.py does.
    barrels._meta_cache.clear()
    barrels._barrel_cache.clear()
    game_tokens = {a: (tokenize(t), tokenize(b)) for a, (t, b) in GAMES.items()}
    token_lists = [tokens for pair in game_tokens.values() for tokens in pair]
    lexicon = build_lexicon_from_tokens(token_lists)
    inverted = build_inverted_index(build_forward_index_from_tokens(game_tokens, lexicon))
    folder = str(tmp_path)
    save_lexicon(lexicon, os.path.join(folder, "lexicon.json"))
    save_barrels(split_into_barrels(inverted, 3), os.path.join(folder, "barrels"))
    return IndexState(lexicon, {}, set(GAMES), {}, None, folder)

def postings(state, word):
    return get_postings(state.lexicon[word], os.path.join(state.index_dir, "barrels"))

def test_added_game_is_findable_and_sorted(tmp_path):
    state = make_state(tmp_path)
    #Reading before the add also warms the cache, so a missing invalidate would show up as stale data.
    before = postings(state, "zombie")
    app_id = add_document(state, {"title": "Zombie Farm Two", "body": "zombie farm sequel"})
    assert app_id == 4
    after = postings(state, "zombie")
    assert [4, 1, 1] in after
    assert after[:len(before)] == before
    assert [e[0] for e in after] == sorted(e[0] for e in after)

def test_new_word_gets_next_id_and_is_saved(tmp_path):
    state = make_state(tmp_path)
    size = len(state.lexicon)
    #"sequel" is the only new word here, so it gets the next free id.
    add_document(state, {"title": "Zombie Farm", "body": "zombie farm sequel"})
    assert state.lexicon["sequel"] == size
    with open(os.path.join(str(tmp_path), "lexicon.json"), encoding="utf-8") as f:
        assert json.load(f)["sequel"] == size

def test_rejected_game_changes_nothing(tmp_path):
    state = make_state(tmp_path)
    path = os.path.join(str(tmp_path), "lexicon.json")
    with open(path, "rb") as f:
        before = f.read()
    with pytest.raises(ValueError):
        add_document(state, {"title": "!!!", "body": "zombie"})
    with open(path, "rb") as f:
        assert f.read() == before

def test_two_adds_get_consecutive_ids(tmp_path):
    state = make_state(tmp_path)
    first = add_document(state, {"title": "Alpha Game", "body": "alpha"})
    second = add_document(state, {"title": "Beta Game", "body": "beta"})
    assert (first, second) == (4, 5)

#Only run this one after Steps 6 to 10 are in add_document (document frequency, metadata, known ids).
def test_document_frequency_and_known_ids(tmp_path):
    state = make_state(tmp_path)
    farm = state.lexicon["farm"]
    add_document(state, {"title": "Farm Two", "body": "farm"})
    assert state.doc_freq[farm] == 1
    assert 4 in state.known_ids
    assert state.metadata[4]["user_added"] is True

def test_duplicate_rejected(tmp_path):
    state = make_state(tmp_path)
    with pytest.raises(ValueError, match="already exists"):
        add_document(state, {"title": "Zombie Farm", "body": "x", "app_id": 1})