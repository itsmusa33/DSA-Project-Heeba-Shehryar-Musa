from trie import Trie, build_trie

def make():
    t = Trie()
    for w, c in [("horror", 500), ("horse", 200), ("hot", 900), ("horn", 50)]:
        t.insert(w, c)
    return t

def test_contains():
    t = make()
    assert t.contains("hot") and not t.contains("ho") and not t.contains("hotel")

def test_find_node():
    t = make()
    assert t.find_node("x") is None
    assert sorted(t.find_node("ho").children) == ["r", "t"]

def test_words_with_prefix():
    t = make()
    assert sorted(t.words_with_prefix("hor")) == ["horn", "horror", "horse"]
    assert t.words_with_prefix("x") == []

def test_suggest_orders_by_count():
    assert make().suggest("ho") == ["hot", "horror", "horse", "horn"]

def test_suggest_limit_five():
    t = Trie()
    for i in range(7):
        t.insert("ab" + "c" * i, i * 10)
    assert len(t.suggest("a")) == 5

def test_input_cleanup():
    t = make()
    assert t.suggest("HO") == t.suggest(" ho ") == t.suggest("data ho") == t.suggest("ho")
    assert t.suggest("   ") == []

def test_stopword_cap():
    t = Trie()
    #Three stopwords share the prefix "th", but only the best 2 may be kept.
    for w, c in [("the", 900), ("this", 800), ("that", 700)]:
        t.insert(w, c, True)
    t.insert("thief", 500)
    assert t.suggest("th") == ["the", "this", "thief"]

def test_build_trie_missing_count():
    #"horse" has no entry in doc_freq, so it should count as 0 and sort last instead of crashing.
    trie = build_trie({"horror": 0, "horse": 1}, {0: 5})
    assert trie.suggest("ho") == ["horror", "horse"]