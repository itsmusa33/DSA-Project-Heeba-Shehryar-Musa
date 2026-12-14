from added_games import load_added_games, restore_added_metadata
from metadata import load_metadata
from add_document import add_document

def test_added_game_is_logged(tmp_path):
    state = make_state(tmp_path)
    add_document(state, {"title": "Zombie Farm", "body": "sequel"})
    games = load_added_games(str(tmp_path))
    assert len(games) == 1 and games[0]["app_id"] == 4 and games[0]["name"] == "Zombie Farm"

def test_rejected_game_is_not_logged(tmp_path):
    state = make_state(tmp_path)
    with pytest.raises(ValueError):
        add_document(state, {"title": "!!!", "body": "x"})
    assert load_added_games(str(tmp_path)) == []

def test_broken_last_line_is_skipped(tmp_path):
    state = make_state(tmp_path)
    add_document(state, {"title": "Zombie Farm", "body": "sequel"})
    with open(os.path.join(str(tmp_path), "added_games.jsonl"), "a", encoding="utf-8") as f:
        f.write('{"app_id": 99, "na')
    assert len(load_added_games(str(tmp_path))) == 1

def test_duplicate_line_in_log_is_loaded_once(tmp_path):
    state = make_state(tmp_path)
    add_document(state, {"title": "Zombie Farm", "body": "sequel"})
    path = os.path.join(str(tmp_path), "added_games.jsonl")
    with open(path, encoding="utf-8") as f:
        line = f.read()
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)
    assert len(load_added_games(str(tmp_path))) == 1

def test_marker_removed_after_successful_add(tmp_path):
    state = make_state(tmp_path)
    add_document(state, {"title": "Zombie Farm", "body": "sequel"})
    assert not os.path.exists(os.path.join(str(tmp_path), "adding.json"))

def test_duplicate_rejected_and_nothing_changes(tmp_path):
    state = make_state(tmp_path)
    path = os.path.join(str(tmp_path), "lexicon.json")
    with open(path, "rb") as f:
        before = f.read()
    with pytest.raises(ValueError, match="already exists"):
        add_document(state, {"title": "Zombie Farm", "body": "brand newword", "app_id": 1})
    assert "newword" not in state.lexicon
    with open(path, "rb") as f:
        assert f.read() == before
    assert state.known_ids == {1, 2, 3}