#Search file.
#It answers the query of a user using the lexicon, the document frequency and the inverted index (or the barrels).
#
#There are 2 kinds of search:
#1) Single word search: the query has one word. The answer is simply the list of that word in the inverted index.
#2) Multi word search: the query has many words. A game is only in the answer if it contains ALL the words of the query.
#   The words do not have to be next to each other, and their order does not matter.
#   It is done by intersecting (finding what is common between) the lists of all the words.
#
#Every answer is a list of [app_id, title_count, body_count] entries, sorted by app_id. This is the same format as the inverted index.
#For a multi word search the counts are the sum of the counts of all the query words in that game.
#The answer is NOT ordered by relevance, ranking will take this list and sort it.
#
#Where the lists come from: if the folder has barrels (a barrels folder with meta.json inside it), only the barrel of a word is loaded from the disk.
#If there are no barrels yet, the whole inverted_index.json is loaded in memory.

import os

from tokenizer import tokenize
from lexicon import load_lexicon
from inverted_index import load_inverted_index
#Renamed on import, so it is not confused with the get_postings method of the SearchEngine class below.
from barrels import get_postings as get_barrel_postings
from document_frequency import load_or_build_document_frequency, get_document_frequency


#Turns the text typed by the user into a clean list of different words.
#The same tokenizer that built the index is used, so the query is cut into words exactly like the games were.
#Words that are repeated in the query are kept only once, as "space space" asks for the same thing as "space".
#Input: a query (string). Output: a list of different words in the order they were typed.
def get_query_words(query):
    tokens = tokenize(query)
    #dict.fromkeys makes a dictionary with the tokens as keys. A dictionary cannot have the same key twice, so repeats vanish.
    #A dictionary also remembers the order things were added in, so the words stay in the order typed.
    return list(dict.fromkeys(tokens))


#Finds the games that are in both lists, using the two pointer method.
#Both lists are in the inverted index format: entries of [app_id, title_count, body_count], sorted by app_id.
#One pointer walks on the first list and the other on the second list, and both only move forward.
#The counts of the kept games are added together, and the input lists are not changed.
def intersect_postings(postings_a, postings_b):
    result = []
    #Both pointers start at the first entry of their list.
    i = 0
    j = 0

    #The loop stops as soon as one list is finished, as nothing from the other list can be in common after that.
    while i < len(postings_a) and j < len(postings_b):
        #Reading the app_id (position 0 of an entry) at both pointers.
        app_id_a = postings_a[i][0]
        app_id_b = postings_b[j][0]

        if app_id_a == app_id_b:
            #The game has both words. Position 1 is the title count and position 2 is the body count.
            result.append([app_id_a,
                           postings_a[i][1] + postings_b[j][1],
                           postings_a[i][2] + postings_b[j][2]])
            #Both pointers move forward, as an app_id is only once in a list.
            i += 1
            j += 1
        elif app_id_a < app_id_b:
            #This game of the first list is not in the second list, so it is skipped.
            i += 1
        else:
            #This game of the second list is not in the first list, so it is skipped.
            j += 1

    return result


#The search engine keeps what is loaded from the disk (lexicon, document frequency and the lists),
#so they are loaded only once and then any number of queries can be answered quickly.
class SearchEngine:

    #index_folder is the folder that build_index.py saved the index files in.
    #barrels_folder is the folder with the barrel files. If it is not given, "barrels" inside the index folder is checked.
    def __init__(self, index_folder, barrels_folder=None):
        self.index_folder = index_folder

        #The lexicon is the dictionary of word -> word id. It is needed to turn the words of the query into ids.
        self.lexicon = load_lexicon(os.path.join(index_folder, "lexicon.json"))

        #The document frequency (word id -> number of games). Built and saved now if it was never built.
        self.document_frequency = load_or_build_document_frequency(index_folder)

        #Deciding where the lists will come from.
        if barrels_folder is None:
            barrels_folder = os.path.join(index_folder, "barrels")
        #meta.json is saved by save_barrels, so if it is there the barrels are there.
        if os.path.exists(os.path.join(barrels_folder, "meta.json")):
            #Barrels are used. Nothing else is loaded now, a barrel is read from the disk when a word needs it.
            self.barrels_folder = barrels_folder
            self.inverted_index = None
        else:
            #No barrels, so the whole inverted index is loaded in memory.
            self.barrels_folder = None
            self.inverted_index = load_inverted_index(os.path.join(index_folder, "inverted_index.json"))

    #Returns the list of [app_id, title_count, body_count] entries of a word id, from the barrels or from the memory.
    #Returns an empty list if the word id has no list. The list returned belongs to the engine, so it must not be changed.
    def get_postings(self, word_id):
        if self.barrels_folder is not None:
            return get_barrel_postings(word_id, self.barrels_folder)
        return self.inverted_index.get(word_id, [])

    #Returns the document frequency of a word typed by a user (0 if the word is in no game).
    def document_frequency_of(self, word):
        return get_document_frequency(word, self.lexicon, self.document_frequency)

    #Single word search. word is the text of the user, it is cleaned by the tokenizer first, so "Zombie!" finds "zombie".
    #Returns the list of entries of the games that contain the word, sorted by app_id.
    #Returns an empty list if the word is not in the lexicon, or if the text is not exactly one word.
    def search_single_word(self, word):
        words = get_query_words(word)
        #A text with no words (like "!!!") or with many words is not a single word query.
        if len(words) != 1:
            return []

        #lexicon.get returns None instead of crashing when the word is not in the lexicon.
        word_id = self.lexicon.get(words[0])
        if word_id is None:
            return []

        #Returning a copy of the list and of every entry in it. The list from get_postings is the one stored in memory
        #(or in the barrel cache), so if the caller sorted or changed it, the index itself would be damaged for every next search.
        return [list(entry) for entry in self.get_postings(word_id)]

    #Multi word search. query is the text of the user. A game is in the result only if it contains every word of the query.
    #Returns the list of entries of those games, sorted by app_id, with the counts added over all the query words.
    #Returns an empty list if one of the words is in no game, as then no game can have all the words.
    def search_multiple_words(self, query):
        words = get_query_words(query)
        if not words:
            return []

        #Turning the words into word ids. If one word is not in the lexicon, the answer is already known to be empty,
        #so the function stops here without loading any list from the disk.
        word_ids = []
        for word in words:
            if word not in self.lexicon:
                return []
            word_ids.append(self.lexicon[word])

        #Sorting the word ids by document frequency, rarest word first.
        #The result can only shrink with every intersection, so starting with the shortest list keeps all the work small.
        word_ids.sort(key=lambda word_id: self.document_frequency.get(word_id, 0))

        #The result starts as a copy of the list of the rarest word.
        results = [list(entry) for entry in self.get_postings(word_ids[0])]

        #Intersecting the result with the list of each next word.
        for word_id in word_ids[1:]:
            #If no game is left, no other word can bring one back, so the rest of the lists are never loaded.
            if not results:
                break
            results = intersect_postings(results, self.get_postings(word_id))

        return results

    #The one function that the rest of the project should call. It decides which kind of search the query needs.
    def search(self, query):
        words = get_query_words(query)
        if not words:
            return []
        if len(words) == 1:
            return self.search_single_word(words[0])
        return self.search_multiple_words(query)
