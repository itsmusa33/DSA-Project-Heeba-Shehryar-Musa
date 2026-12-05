#Document frequency file.
#Document frequency of a word is the number of different games (documents) that contain that word at least once.
#It is NOT the total number of times the word is used. A word used 50 times in one game still counts as 1 for that game.
#Example: if "zombie" is found in 3 different games, its document frequency is 3.

#As the inverted index stores exactly one entry for every (word, game) pair,
#the document frequency of a word is simply the length of its list in the inverted index.

import json
import os

from tokenizer import tokenize
from inverted_index import load_inverted_index

#Name of the file the document frequency is saved in. It is kept next to the inverted index.
DOCUMENT_FREQUENCY_FILE = "document_frequency.json"


#Input: the inverted index (a dictionary of word id -> list of [app_id, title_count, body_count] entries).
#Output: a dictionary of word id -> number of games that contain the word.
def build_document_frequency(inverted_index):
    #Initializing an empty dictionary. Keys will be word ids and values will be the number of games.
    document_frequency = {}

    #Looping through every word id and its list of entries.
    for word_id, entries in inverted_index.items():
        #Each entry belongs to one different game, so the length of the list is the number of games.
        document_frequency[word_id] = len(entries)

    #Returning after the loop has finished, so every word is counted.
    return document_frequency


def save_document_frequency(document_frequency, path):
    #Getting only the folder part from the path for os.makedirs function to make the folder.
    folder = os.path.dirname(path)
    #Checking if the path contains the folder or not as the program will crash if no folder exists.
    if folder:
        os.makedirs(folder, exist_ok=True)
    #Opening the file for writing purposes and naming it f.
    with open(path, "w", encoding="utf-8") as f:
        #Writing the document frequency as json text in file.
        json.dump(document_frequency, f)


def load_document_frequency(path):
    #Opening the saved document frequency file for reading purposes.
    with open(path, "r", encoding="utf-8") as f:
        #Reads the json text and stores it in a temporary variable called raw.
        raw = json.load(f)
    #JSON stores dictionary keys as strings, so converting word ids back into integers.
    document_frequency = {int(word_id): count for word_id, count in raw.items()}
    return document_frequency


#Returns the document frequency of one word typed by a user.
#The word goes through the tokenizer first, so "Zombie!" and "zombie" give the same answer.
#Returns 0 if the word is not in the lexicon or if the text is not exactly one word.
def get_document_frequency(word, lexicon, document_frequency):
    tokens = tokenize(word)
    #Only a text that becomes exactly one token has a document frequency of its own.
    if len(tokens) != 1:
        return 0
    #lexicon.get returns None instead of crashing when the word is not in the lexicon.
    word_id = lexicon.get(tokens[0])
    if word_id is None:
        return 0
    #A word that is in the lexicon should be in the document frequency too, but 0 is a safety value.
    return document_frequency.get(word_id, 0)


#Loads document_frequency.json from the index folder.
#If the file does not exist yet, it is built from inverted_index.json and saved for the next run.
def load_or_build_document_frequency(index_folder):
    path = os.path.join(index_folder, DOCUMENT_FREQUENCY_FILE)

    #Case 1: the file was already built before, so reading it is enough.
    if os.path.exists(path):
        return load_document_frequency(path)

    #Case 2: the file is missing. The inverted index is needed to build it.
    inverted_path = os.path.join(index_folder, "inverted_index.json")
    if not os.path.exists(inverted_path):
        raise FileNotFoundError("Neither " + path + " nor " + inverted_path + " exists. Run build_index.py first.")

    inverted_index = load_inverted_index(inverted_path)
    document_frequency = build_document_frequency(inverted_index)
    #Saving the result means the inverted index does not have to be loaded again for this purpose.
    save_document_frequency(document_frequency, path)
    return document_frequency