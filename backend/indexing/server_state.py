import os
import sys

#The trie and the semantic code live in other folders, so those folders are added to the search path.
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(_here, "..", "autocomplete"))
sys.path.append(os.path.join(_here, "..", "search"))

from lexicon import load_lexicon
from document_frequency import load_or_build_document_frequency
from metadata import load_metadata, load_description_offsets
from add_document import IndexState, PENDING_FILE
from trie import build_trie, STOPWORDS
from semantic import load_semantic_resources

#Loading everything the server needs, once, when it starts. It is slow (about 12 s), so it must never run per query.
#Returns the IndexState (used for adding games and for lookups) and the semantic resources (words, unit matrix, word_to_row), or None if no GloVe file is given.
def load_state(index_dir, glove_path=None):
    #If this file exists, an earlier add stopped halfway. The game is not shown in results (its metadata is saved last), but some files may be partly updated.
    if os.path.exists(os.path.join(index_dir, PENDING_FILE)):
        print("WARNING: an earlier add did not finish (see adding.json). Rebuild the index to be safe.")

    lexicon = load_lexicon(os.path.join(index_dir, "lexicon.json"))
    doc_freq = load_or_build_document_frequency(index_dir)
    metadata = load_metadata(index_dir)
    offsets = load_description_offsets(index_dir)
    trie = build_trie(lexicon, doc_freq)
    #known_ids is the set of existing app ids (integers), used by the duplicate check.
    state = IndexState(lexicon, doc_freq, set(metadata), metadata, trie, index_dir, STOPWORDS, offsets)
    semantic = load_semantic_resources(glove_path, lexicon) if glove_path else None
    return state, semantic