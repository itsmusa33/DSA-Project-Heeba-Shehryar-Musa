#This is the barrels file.
#Main idea is to divide our inverted index into a bunch of files, where each file will hold particular word ids.
#This is to optimize the searching process for a particular word.

import os 
import json
#OrderedDict is the dict that remembers the order things were added or used.
from collections import OrderedDict
#bisect finds the position where a new entry belongs in an already sorted list.
#So posting lists stay sorted by app id.
import bisect

N_BARRELS = 32
#Maximum number of barrels kept in memory at once. One barrel is about 39 MB in RAM, so 8 barrels is about 320 MB.
MAX_CACHED_BARRELS = 8

#Remembering the barrel count of each barrel folder once it has been read from meta.json.
#Keys are folder paths and values are n_barrels.
#So the file is read only on the first lookup and not on every call.
_meta_cache = {}

#Keeping recently used barrels in memory so the same barrel is not parsed from disk again for every word.
#Keys are (folder, barrel_number) and values are the loaded barrels. OrderedDict remembers the order of use, oldest first.
_barrel_cache = OrderedDict()

#n_barrels is the number of barrels
#We will be using 32 as n_barrels for now
def split_into_barrels(inverted_index, n_barrels):
    #Making a list "barrels" and each position in the list will refer to a barrel.
    #Making n_barrels separate empty dictionaries, one for each barrel, before any word is placed.
    barrels = [{} for _ in range(n_barrels)]
    #Looping through inverted index to get word ids and associated entries.
    for word_id, entries in inverted_index.items():
        #Calculating which barrel a word would go into.
        #The remainder of word_id by our selected number of barrels "32" gives the barrel number.
        #Using modulo and not division (word_id // size) because ids are first-seen.
        #So common words have low ids and division put 78% of all postings in barrel 0. (TESTED)
        barrel_number = word_id % n_barrels
        #Putting the word and its list of games into that barrel.
        barrels[barrel_number][word_id] = entries
    #Returning after the loop has finished, so every word is placed.
    return barrels

#Saving one barrel to its own file, through a temporary file, so a search never reads a half-written file.
#Used when a game is added, because rewriting all 32 barrels for one game would be far too slow.
def save_barrel(folder, barrel_number, barrel):
    #Creating the folder for the barrel files if it does not exist yet. 
    #exist_ok=True stops it from crashing if the folder is already there.
    os.makedirs(folder, exist_ok=True)

    #Building the real path of this barrel's file, and a temporary path next to it (the same name with .tmp added).
    #The temporary file must be in the same folder, because swapping files only works on the same drive
    real_path = os.path.join(folder, f"barrel_{barrel_number}.json")
    temp_path = f"{real_path}.tmp"

    #Writing the whole barrel to the temporary file first. A search reading the real file is not affected while this happens.
    #The with block closes the file when it ends, so everything is on disk before the swap below.
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(barrel, f)

    #Swapping the finished file in for the real one in a single step, so a search sees either the complete old barrel or the complete new one.
    #os.replace overwrites an existing file on Windows too, which os.rename would not do.    
    os.replace(temp_path,real_path)

def save_barrels(barrels,folder):
    #Creating the folder for the barrel files if it does not exist yet. 
    #exist_ok=True stops it from crashing if the folder is already there.
    os.makedirs(folder, exist_ok=True)

    for number, barrel in enumerate(barrels):
        #Building the file name from the barrel number, for example barrel_5.json.
        name = f"barrel_{number}.json"
        #Joining the folder and the file name into one path, using the right slash for the system.
        path = os.path.join(folder, name)
        #Opening the file for writing (it is created if it does not exist) and saving the barrel as json text.
        #The word ids (keys) become strings in the file, so they must be converted back to integers when loading.
        with open(path, "w", encoding="utf-8") as f:
            json.dump(barrel, f)

    #Saving the number of barrels in a small file called meta.json, next to the barrel files.
    #A word's barrel is word_id % n_barrels, so search must use the same count that was used to build.
    #Reading it from this file means the two can never disagree, even if N_BARRELS is changed later.
    meta_path = os.path.join(folder, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"n_barrels": len(barrels)}, f)

def load_barrel(folder,barrel_number):
    name = f"barrel_{barrel_number}.json"
    #Joining the folder and the file name into one path, using the right slash for the system.
    path = os.path.join(folder, name)
    with open(path, "r", encoding="utf-8") as f:
    #Reads the json text and stores it a temp variable 'raw'.
    #raw holds the barrel exactly as it was in the file, so all the word ids (keys) are still strings like "4812".
        raw = json.load(f)
    #Converting the word ids (keys) back to integers. 
    #The values are lists of integers already, so they are kept as they are.
    barrel = {int(word_id): entries for word_id, entries in raw.items()}
    return barrel

#Returns the number of barrels used to build the barrels in this folder.
#It reads meta.json only the first time; after that the stored number is reused.
def get_n_barrels(folder):
    #If this folder was already read, returning the remembered number without touching the disk.
    if folder in _meta_cache:
        return _meta_cache[folder]
    #First time for this folder: reading meta.json, for example {"n_barrels": 32}.
    meta_path = os.path.join(folder, "meta.json")
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    #Storing the number so the next call finds it in the cache.
    _meta_cache[folder] = meta["n_barrels"]
    return _meta_cache[folder]

#Returns a barrel, loading it from disk only if it is not already in the cache.
def get_barrel(folder, barrel_number):
    #The key is a tuple of folder and barrel number, so barrels from different folders never get mixed up.
    key = (folder, barrel_number)
    #Cache hit if the barrel is already in memory.
    #move_to_end marks it as the most recently used, so it goes to the back of the line for eviction.
    if key in _barrel_cache:
        _barrel_cache.move_to_end(key)
        return _barrel_cache[key]
    #Case for cache miss
    #Loading the barrel from disk and storing it at the end, as the most recently used.
    barrel = load_barrel(folder,barrel_number)
    _barrel_cache[key] = barrel
    #If the cache is over its limit, removing the oldest entry. 
    #last=False removes from the front, which is the least recently used.
    if len(_barrel_cache) > MAX_CACHED_BARRELS:
        _barrel_cache.popitem(last=False)
    return barrel

#Removes a barrel from the cache, because its file just changed and the cached copy is out of date".
def invalidate_barrel(folder, barrel_number):
    #The key is a tuple of folder and barrel number, so barrels from different folders never get mixed up.
    key = (folder, barrel_number)
    #pop removes the key if it exists. 
    # If not, it returns the second value (None) and does nothing so it's safe to call on every changed barrel.
    #delete raises a KeyError if the barrel isn't cached. And most of the time it won't be as a barrel is only cached if a search has used it recently.
    _barrel_cache.pop(key,None)

def get_postings(word_id, folder):
    #Getting the barrel count (read from meta.json only once, then cached).
    n_barrels = get_n_barrels(folder)
    #Working out which barrel holds this word, using the same modulo rule that was used to split.
    barrel_number = word_id % n_barrels
    #Loading only that one barrel file, not the whole inverted index.
    barrel = get_barrel(folder, barrel_number)
    #get returns the value if the key exists, and an empty list if it does not.
    return barrel.get(word_id, [])

def get_postings_for_words(word_ids, folder):
    """Retrieve postings lists for a list of word IDs from sharded index barrels."""
    # Find the total number of barrels in the index directory
    n_barrels = get_n_barrels(folder)
    
    # Initialize an empty dictionary to store {word_id: postings}
    result = {}
    
    for word_id in word_ids:
        # Determine which barrel holds this word ID using modulo hashing
        barrel_number = word_id % n_barrels
        
        # Load the barrel (relies on LRU cache so shared barrels are only parsed once)
        barrel = get_barrel(folder, barrel_number)
        
        # Fetch the postings list for the word ID, defaulting to an empty list if missing
        result[word_id] = barrel.get(word_id, [])
        
    return result


def add_to_barrel(barrel, app_id, doc_counts):
    for word_id, counts in doc_counts.items():
        if word_id not in barrel:
            barrel[word_id] = []
        entries = barrel[word_id]
        #bisect_left finds the position where this app id belongs in the sorted list.
        #Searching with [app_id] works because lists compare item by item, and each entry starts with its app id.
        position = bisect.bisect_left(entries, [app_id])
        #If an entry with this app id is already at that position, the game was added before, so skipping it.
        if position < len(entries) and entries[position][0] == app_id:
            continue
        #Inserting the new entry at that position keeps the list sorted.
        entries.insert(position, [app_id, counts[0], counts[1]])

#Sorts a new game's word counts ({word_id: [title_count, body_count]}) into one group per barrel: {barrel_number: {word_id: counts}}.
def group_by_barrel(doc_counts, n_barrels):
    #Group words by barrel so each affected barrel file is loaded, updated, and saved only once instead of reloading on every single word
    groups = {}
    for word_id, counts in doc_counts.items():
        #Using the exact same modulo rule as split_into_barrels during index building.
        #otherwise words get saved to a barrel where search never looks.
        barrel_number = word_id % n_barrels
        # Only create an entry when a barrel actually receives a word, so unused
        # barrels do not appear in the returned dictionary and never get loaded.
        if barrel_number not in groups:
            groups[barrel_number] = {}

        groups[barrel_number][word_id] = counts

    return groups

def add_document_to_barrels(app_id, doc_counts, folder):
    # Read barrel count from meta.json (cached after first call) so the routing rule always matches the one used when the index was built.
    n_barrels = get_n_barrels(folder)

    # Group words by barrel so each affected barrel is loaded, updated, and saved only once.
    groups = group_by_barrel(doc_counts, n_barrels)
    for barrel_number, words_for_this_barrel in groups.items():
        #Use load_barrel instead of get_barrel to read a fresh copy from disk.
        #get_barrel returns the live cached dict read by active searches, so mutating it in place would corrupt mid-flight search results.
        barrel = load_barrel(folder, barrel_number)
        # Insert the game into each word's posting list in sorted app_id order
        add_to_barrel(barrel, app_id, words_for_this_barrel)
        # Atomically write the updated barrel to disk via temporary-file swap.
        save_barrel(folder, barrel_number, barrel)
        # Invalidate the cache AFTER saving so a concurrent search cannot
        # re-cache the old file before the new one is written; the next search will cleanly load the updated barrel.
        invalidate_barrel(folder, barrel_number)