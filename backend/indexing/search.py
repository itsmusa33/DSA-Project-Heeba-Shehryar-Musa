#Search file.
#It answers the query of a user using the lexicon, the document frequency and the inverted index.
#
#There are 2 kinds of search:
#1) Single word search: the query has one word. The answer is the list of that word in the inverted index.
#2) Multi word search: the query has many words. A game is only in the answer if it contains ALL the words of the query.
#   The words do not have to be next to each other, and their order does not matter.
#   It is done by intersecting (finding what is common between) the lists of all the words.

#Every answer is a list of [app_id, title_count, body_count] entries, sorted by app_id. This is the same format as the inverted index.
#For a multi word search the counts are the sum of the counts of all the query words in that game.
#The answer is NOT ordered by relevance, ranking will take this list and sort it.

import os

from tokenizer import tokenize
from lexicon import load_lexicon
from inverted_index import load_inverted_index
from document_frequency import load_or_build_document_frequency, get_document_frequency


#Turns the text typed by the user into a clean list of different words.
#The same tokenizer that built the index is used, so the query is cut into words exactly like the games were.
#Words that are repeated in the query are kept only once, as "space space" asks for the same thing as "space".
#Input: a query (string). Output: a list of different words in the order they were typed.
def get_query_words(query):
    tokens = tokenize(query)
    #dict.fromkeys removes repeated words and keeps the order in which they first appeared.
    return list(dict.fromkeys(tokens))


#Finds the games that are in both lists, using the two pointer method.
#Both lists are sorted by app_id, so each pointer only has to move forward.
#The counts of games that are kept are added together for the words that were searched.
#The input lists are not changed.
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
            #The game has both words, so adding their title counts and body counts.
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


#The search engine keeps the lexicon, document frequency and inverted index in memory,
#so they are loaded only once and then any number of queries can be answered.
class SearchEngine:

    #index_folder is the folder that build_index.py saved the index files in.
    def __init__(self, index_folder):
        self.index_folder = index_folder

        #The lexicon is the dictionary of word -> word id. It turns query words into ids.
        self.lexicon = load_lexicon(os.path.join(index_folder, "lexicon.json"))

        #The document frequency is loaded from its file or built if the file does not exist yet.
        self.document_frequency = load_or_build_document_frequency(index_folder)

        #The inverted index contains the posting list for every word id.
        self.inverted_index = load_inverted_index(os.path.join(index_folder, "inverted_index.json"))

    #Returns the document frequency of a word typed by a user.
    #Returns 0 if the word is not in the lexicon or the text is not exactly one word.
    def document_frequency_of(self, word):
        return get_document_frequency(word, self.lexicon, self.document_frequency)

    #Returns the list of games belonging to a word id.
    #A missing word id gives an empty list instead of an error.
    def get_postings(self, word_id):
        return self.inverted_index.get(word_id, [])

    #Single word search. The word is cleaned by the tokenizer first, so "Zombie!" finds "zombie".
    #Returns an empty list if the word is not in the lexicon or the text is not exactly one word.
    def search_single_word(self, word):
        words = get_query_words(word)
        #A text with no words or with many words is not a single word query.
        if len(words) != 1:
            return []

        #lexicon.get returns None instead of crashing when the word is not in the lexicon.
        word_id = self.lexicon.get(words[0])
        if word_id is None:
            return []

        #Returning copies so the caller cannot change the inverted index stored in the engine.
        return [list(entry) for entry in self.get_postings(word_id)]

    #Multi word search. A game is in the result only if it contains every word of the query.
    #Returns the list of matching games with the counts added over all the query words.
    def search_multiple_words(self, query):
        words = get_query_words(query)
        if not words:
            return []

        #Turning the words into word ids. If one word is not in the lexicon, the answer is already empty.
        word_ids = []
        for word in words:
            if word not in self.lexicon:
                return []
            word_ids.append(self.lexicon[word])

        #Sorting the word ids by document frequency, rarest word first.
        #The result can only shrink with every intersection, so starting with the shortest list keeps the work smaller.
        word_ids.sort(key=lambda word_id: self.document_frequency.get(word_id, 0))

        #The result starts as a copy of the list of the rarest word.
        results = [list(entry) for entry in self.get_postings(word_ids[0])]

        #Intersecting the result with the list of each next word.
        for word_id in word_ids[1:]:
            #If no game is left, no other word can bring one back, so the search can stop early.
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
