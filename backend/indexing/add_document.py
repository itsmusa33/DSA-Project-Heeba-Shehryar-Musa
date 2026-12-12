# This is the file to add new documents (games) to our dataset.
# The main idea is that when a user adds a game, we update every data structure that holds words,
# in a way that doesn't leave the index broken while the searches keep on working.
import os
import json
import threading
from datetime import date
from document_frequency import save_document_frequency
from tokenizer import tokenize
from lexicon import add_words_to_lexicon, save_lexicon
from forward_index import count_tokens
from barrels import add_document_to_barrels
from metadata import record_from_values, save_metadata, append_description, METADATA_FILE

#Largest file accepted from a user, so an upload cannot freeze the server (1 MB).
MAX_FILE_BYTES = 1_000_000

# Module-level lock so concurrent add_document calls execute one at a time,
# while read-only searches never acquire it and remain unblocked.
_add_lock = threading.Lock()

class IndexState:
    # Holds the live in-memory index structures and the root index directory path
    # needed to update the search index when adding a new document.
    # stopwords is the set of very common words, passed in by whoever starts the server, so this file does not import from the autocomplete folder.
    def __init__(self, lexicon, doc_freq, known_ids, metadata, trie, index_dir, stopwords=(),desc_offsets=None):
        self.lexicon = lexicon
        self.doc_freq = doc_freq
        self.known_ids = known_ids
        self.metadata = metadata
        self.trie = trie
        self.index_dir = index_dir
        self.stopwords = stopwords
        self.desc_offsets = desc_offsets

#Reading a file's text safely: rejecting files that are too big or not valid UTF-8, with a clear message.
def _read_text_file(path):
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise ValueError("The file is too large (limit 1 MB).")
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except UnicodeDecodeError:
        raise ValueError("The file is not valid UTF-8 text.")

#JSON file in the dataset format. It can hold one game or a list of games.
#The dataset calls the fields name and description, so those are converted to title and body.
def add_from_json(state, path):
    if not path.lower().endswith(".json"):
        raise ValueError("Only .json files are accepted here.")
    try:
        data = json.loads(_read_text_file(path))
    except json.JSONDecodeError:
        raise ValueError("The file is not valid JSON.")
    games = data if isinstance(data, list) else [data]
    added, rejected = [], []
    for game in games:
        record = {
            "title": game.get("name", ""),
            "body": (game.get("short_description") or "") + " " + (game.get("description") or ""),
            "app_id": game.get("app_id"),
        }
        #One bad game must not stop the rest, so each error is collected and reported at the end.
        try:
            added.append(add_document(state, record))
        except ValueError as e:
            rejected.append(str(e))
    return added, rejected

#Plain text file: the first line is the title and everything after it is the description.
def add_from_text(state, path):
    if not path.lower().endswith(".txt"):
        raise ValueError("Only .txt files are accepted here.")
    lines = _read_text_file(path).splitlines()
    if not lines:
        raise ValueError("The file is empty.")
    return add_document(state, {"title": lines[0], "body": " ".join(lines[1:])})

#Form fields typed in the user interface.
def add_from_form(state, title, description):
    return add_document(state, {"title": title, "body": description})

# Preparing one new game for adding: checking it, tokenizing it, and adding its words to the lexicon and counting them.
# record is a dict with a title and a body, known_ids is the set of app ids that already exist.
def prepare_document(record, lexicon, known_ids):
    # Tokenizing the title and the body separately, the same way the build does it.
    # So the counts of an added game mean the same thing as the counts of the 50,000 original games.
    title_tokens = tokenize(record["title"])
    body_tokens = tokenize(record["body"])

    # Rejecting a game whose title has no words (blank, or only symbols).
    # Such a game cannot be found by its name, and title matches count more in ranking, so it would rank badly.
    # The body is allowed to be empty, because a text file with one line has a title and no description.
    if not title_tokens:
        raise ValueError("The title has no searchable words.")

    # Using the app id from the record if it has one, otherwise the largest existing id plus 1.
    app_id = record.get("app_id")
    if app_id is None:
        app_id = max(known_ids, default=0) + 1
    else:
        app_id = int(app_id)

    #Rejecting a game whose app id already exists.
    #This runs before the lexicon is touched, so a rejected game changes nothing in memory or on disk.
    #Updating an existing game would need its old postings removed from every word's list, which the spec does not ask for.
    if app_id in known_ids:
        raise ValueError(f"Game {app_id} already exists.")

    # Adding the words of the new game to the lexicon before counting tokens,
    # so that new words that aren't present in the lexicon get the next free word ids.
    games_words = title_tokens + body_tokens
    add_words_to_lexicon(games_words, lexicon)

    doc_counts = count_tokens(title_tokens, body_tokens, lexicon)
    return app_id, doc_counts

#Building the metadata record of a game added by a user, using the metadata file's own builder so the fields match the 50,000 original games.
#A user has no review data, so review_count is 0 (no popularity boost) and positive_ratio is the dataset median (0.815), which avoids a penalty.
#The release date is today, and is_custom marks the game as added by a user. The body becomes the description, and the short one is cut from it.
def make_default_metadata(app_id, record):
    return record_from_values(
        app_id=app_id,
        name=record["title"],
        description=record["body"],
        release_date=date.today().isoformat(),
        review_count=0,
        positive_ratio=0.815,
        is_custom=True,
    )

# Validates a single record and adds it to the lexicon, barrels, document frequency, metadata and trie so it becomes searchable.
# state is an IndexState holding live in-memory structures and index_dir; record is a dict with title, body, and optional app_id.
# Returns the assigned or validated int app_id for the added document.
def add_document(state, record):
    # Acquire the lock for the entire update so two concurrent adds cannot race on app_id assignment or overwrite each other's files.
    with _add_lock:
        old_lexicon_size = len(state.lexicon)

        # Validating the record, tokenizing text, and adding any new words to the in-memory lexicon.
        # Raises an error here if invalid, before any files on disk are touched, so rejected games leave disk state intact.
        app_id, doc_counts = prepare_document(record, state.lexicon, state.known_ids)

        # Collect the brand-new words added to the lexicon during prepare_document.
        new_words = [
            word for word, word_id in state.lexicon.items()
            if word_id >= old_lexicon_size
        ]

        # Derive the lexicon file path and barrels directory path from the root index directory.
        lexicon_path = os.path.join(state.index_dir, "lexicon.json")
        barrels_dir = os.path.join(state.index_dir, "barrels")

        # Save the lexicon to disk BEFORE updating barrels.
        # If a crash happens before barrels finish saving, an extra word in
        # the lexicon with no postings is harmless, whereas a barrel pointing
        # to a missing word_id in the lexicon would break search.
        save_lexicon(state.lexicon, lexicon_path)

        # Insert the new game's word counts into every affected barrel
        # file on disk and invalidate those barrels in the search cache.
        add_document_to_barrels(app_id, doc_counts, barrels_dir)

        # Counting this game once for every word it contains. A word's document frequency is the number of games that contain it.
        for word_id in doc_counts:
            state.doc_freq[word_id] = state.doc_freq.get(word_id, 0) + 1
        save_document_frequency(state.doc_freq, os.path.join(state.index_dir, "document_frequency.json"))

        # The metadata record goes in last, so a game only shows up in results once everything else has been saved.
        # The description goes to disk first, then the metadata record. Metadata is saved last, so a game only appears in results once everything else is saved.
        meta_record, raw_description = make_default_metadata(app_id, record)
        if state.desc_offsets is not None:
            append_description(state.index_dir, app_id, raw_description, state.desc_offsets)
        state.metadata[app_id] = meta_record
        save_metadata(state.metadata, os.path.join(state.index_dir, METADATA_FILE))

        # Only new words go into the trie. Inserting an existing word again would list it twice.
        if state.trie is not None:
            for word in new_words:
                state.trie.insert(word, 1, word in state.stopwords)

        # Marking the id as existing only now, after everything was saved, so a game that failed halfway is never counted as added.
        state.known_ids.add(app_id)

        return app_id