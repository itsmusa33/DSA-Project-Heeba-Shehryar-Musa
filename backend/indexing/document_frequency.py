#Document frequency file.
#The document frequency of a word is the number of different games (documents) that contain that word at least once.
#It is NOT the total number of times the word is used. A word used 50 times in one game still counts as 1 for that game.
#Example: if "zombie" is found in 3 different games, its document frequency is 3.
#
#The document frequency is used in 3 places:
#1) Search: when a query has many words, the word with the smallest document frequency (the rarest word) is looked up first.
#   Its list of games is the shortest, so the lists of the other words are cut down quickly and a word that is in no game ends the search early.
#2) Ranking: rare words are more important than common words (a game containing "zombie" says more than a game containing "the").
#   The usual formula for this is idf = log(total games / document frequency), which needs the document frequency.
#3) Autocomplete: suggestions can be ordered so that the words found in more games come first.
#
#As the inverted index stores exactly one entry for every (word, game) pair,
#the document frequency of a word is simply the length of its list in the inverted index.
#To run this file on its own type: python document_frequency.py --index ../../data/index/full

import argparse
import json
import os

from tokenizer import tokenize
from lexicon import load_lexicon
from inverted_index import load_inverted_index

#Name of the file the document frequency is saved in. It is kept next to lexicon.json and inverted_index.json.
DOCUMENT_FREQUENCY_FILE = "document_frequency.json"


#Input: the inverted index (a dictionary of word id -> list of [app_id, title_count, body_count] entries).
#Output: a dictionary of word id -> number of games that contain the word.
def build_document_frequency(inverted_index):
    #Initializing an empty dictionary. Keys will be word ids and values will be the number of games.
    document_frequency = {}

    #Looping through every word id and its list of entries.
    for word_id, entries in inverted_index.items():
        #Each entry in the list belongs to one different game, so the length of the list is the number of games.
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
    with open(path, "r", encoding="utf-8") as f:
        #Reads the json text and stores it in a temporary variable called raw.
        #JSON can only have text keys, so the word ids in raw are strings like "0". The values are integers.
        raw = json.load(f)
    #Converting the word ids (keys) back to integers, same as the lexicon and inverted index loaders do.
    document_frequency = {int(word_id): count for word_id, count in raw.items()}
    return document_frequency


#Returns the document frequency of one word typed by a user.
#The word goes through the tokenizer first, so "Zombie!" and "zombie" give the same answer.
#Returns 0 if the word is not in the lexicon (it is in no game) or if the text is not exactly one word.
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
#If the file does not exist yet, it is built from inverted_index.json and saved, so it is built only once.
#Search uses this function, so nobody has to remember to run the build step by hand.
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
    #Saving the result so the next start does not have to load the whole inverted index again.
    save_document_frequency(document_frequency, path)
    return document_frequency


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", default="data")
    args = parser.parse_args()

    #Building the document frequency from the inverted index and the lexicon that build_index.py saved.
    inverted_index = load_inverted_index(os.path.join(args.index, "inverted_index.json"))
    lexicon = load_lexicon(os.path.join(args.index, "lexicon.json"))
    document_frequency = build_document_frequency(inverted_index)
    save_document_frequency(document_frequency, os.path.join(args.index, DOCUMENT_FREQUENCY_FILE))

    #Printing a short summary so the numbers can be checked by eye.
    print("Words:", len(document_frequency))

    #Words found in only one game. These are usually names, typos and numbers.
    only_one_game = sum(1 for count in document_frequency.values() if count == 1)
    print("Words found in only 1 game:", only_one_game)

    #The reverse of the lexicon (word id -> word), needed to print the actual words.
    id_to_word = {word_id: word for word, word_id in lexicon.items()}
    #Sorting the (word id, count) pairs by count, biggest first, and keeping the first 10.
    most_common = sorted(document_frequency.items(), key=lambda pair: pair[1], reverse=True)[:10]
    print("10 words found in the most games:")
    for word_id, count in most_common:
        print("  %-12s %d" % (id_to_word[word_id], count))
    print("Saved to", os.path.join(args.index, DOCUMENT_FREQUENCY_FILE))


if __name__ == "__main__":
    main()
