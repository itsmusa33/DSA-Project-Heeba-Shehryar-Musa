# Basic keyword search using the lexicon and inverted index.

import os

from tokenizer import tokenize
from lexicon import load_lexicon
from inverted_index import load_inverted_index


def get_query_words(query):
    """Clean a query and remove repeated words while keeping their order."""
    return list(dict.fromkeys(tokenize(query)))


def intersect_postings(postings_a, postings_b):
    """Return games present in both sorted posting lists."""
    result = []
    i = 0
    j = 0

    while i < len(postings_a) and j < len(postings_b):
        app_id_a = postings_a[i][0]
        app_id_b = postings_b[j][0]

        if app_id_a == app_id_b:
            result.append([
                app_id_a,
                postings_a[i][1] + postings_b[j][1],
                postings_a[i][2] + postings_b[j][2],
            ])
            i += 1
            j += 1
        elif app_id_a < app_id_b:
            i += 1
        else:
            j += 1

    return result


class SearchEngine:
    """Load an index once and use it to answer keyword queries."""

    def __init__(self, index_folder):
        self.lexicon = load_lexicon(os.path.join(index_folder, "lexicon.json"))
        self.inverted_index = load_inverted_index(
            os.path.join(index_folder, "inverted_index.json")
        )

    def get_postings(self, word_id):
        return self.inverted_index.get(word_id, [])

    def search_single_word(self, query):
        words = get_query_words(query)
        if len(words) != 1:
            return []

        word_id = self.lexicon.get(words[0])
        if word_id is None:
            return []

        # Return copies so the caller cannot change the stored index.
        return [list(entry) for entry in self.get_postings(word_id)]

    def search_multiple_words(self, query):
        words = get_query_words(query)
        if not words:
            return []

        word_ids = []
        for word in words:
            word_id = self.lexicon.get(word)
            if word_id is None:
                return []
            word_ids.append(word_id)

        results = [list(entry) for entry in self.get_postings(word_ids[0])]
        for word_id in word_ids[1:]:
            results = intersect_postings(results, self.get_postings(word_id))
            if not results:
                break

        return results

    def search(self, query):
        words = get_query_words(query)
        if not words:
            return []
        if len(words) == 1:
            return self.search_single_word(words[0])
        return self.search_multiple_words(query)
