#This is the file to add new documents (games) to our dataset.
#The main idea is that when a user adds a game, we update every data structure that holds words,
#In a way that doesn't leave the index broken while the searches keep on working.
from tokenizer import tokenize
from lexicon import add_words_to_lexicon, save_lexicon
from forward_index import count_tokens
from barrels import add_document_to_barrels
import threading

# Module-level lock so concurrent add_document calls execute one at a time,
# while read-only searches never acquire it and remain unblocked.
_add_lock = threading.Lock()

class IndexState:
    #Holds the live in-memory index structures and folder path needed to update the search index when adding a new document.
    def __init__(self, lexicon, doc_freq, known_ids, metadata, trie, folder):
        self.lexicon = lexicon
        self.doc_freq = doc_freq
        self.known_ids = known_ids
        self.metadata = metadata
        self.trie = trie
        self.folder = folder

#Preparing one new game for adding: checking it, tokenizing it, and adding its words to the lexicon and counting them.
#record is a dict with a title and a body, known_ids is the set of app ids that already exist.
def add_document(record, lexicon, known_ids):
    #Tokenizing the title and the body separately, the same way the build does it.
    #So the counts of an added game mean the same thing as the counts of the 50,000 original games.
    title_tokens = tokenize(record["title"])
    body_tokens = tokenize(record["body"])

    #Rejecting a game whose title has no words (blank, or only symbols).
    #Such a game cannot be found by its name, and title matches count more in ranking, so it would rank badly.
    #The body is allowed to be empty, because a text file with one line has a title and no description.
    if not title_tokens:
        raise ValueError("The title has no searchable words.")

    #Using the app id from the record if it has one, otherwise the largest existing id plus 1.
    #The duplicate check will go here once i ask sir faisal.
    app_id = record.get("app_id")
    if app_id is None:
        app_id = max(known_ids, default=0) + 1
    else:
        app_id = int(app_id)

    #Tokenizing the words of the new game.
    #Adding them to lexicon so that before counting tokens, so that if there are new words that aren't present in the lexicon 
    #they get added and are assigned new word ids.
    games_words = title_tokens + body_tokens
    add_words_to_lexicon(games_words, lexicon)

    doc_counts = count_tokens(title_tokens, body_tokens, lexicon)
    return app_id, doc_counts

def add_document(state, record):
   #Validates a single record and adds it to the lexicon and barrel files so it becomes searchable via get_postings.
    """
    Args:
        state (IndexState): Live in-memory index structures and folder path.
        record (dict): Raw game record containing title, body, and optional app_id.
    Returns:
        int: The assigned or validated app_id for the added document.
    """
    # Acquire the lock for the entire update so two concurrent adds cannot race on app_id assignment or overwrite each other's files.
    with _add_lock:
        old_lexicon_size = len(state.lexicon)

        # Validating the record, tokenizing text, and adding any new words to the in-memory lexicon. 
        # Raises an error here if invalid—before any files on disk are touched—so rejected games leave disk state intact.
        app_id, doc_counts = add_document(record, state.lexicon, state.known_ids)

        # Collect the brand-new words added to the lexicon during Step 2.
        new_words = [
            word for word, word_id in state.lexicon.items()
            if word_id >= old_lexicon_size
        ]

        # Step 4: Save the lexicon to disk BEFORE updating barrels.
        # If a crash happens before barrels finish saving, an extra word in
        # the lexicon with no postings is harmless, whereas a barrel pointing
        # to a missing word_id in the lexicon would break search.
        save_lexicon(state.lexicon, state.folder)

        # Step 5: Insert the new game's word counts into every affected barrel
        # file on disk and invalidate those barrels in the search cache.
        add_document_to_barrels(app_id, doc_counts, state.folder)

        # Temporary return for Session 1 testing (Steps 6-10 will be added
        # before this return once teammate's add_metadata is ready).
        return app_id