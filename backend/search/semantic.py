#This file handles semantic search
#That is finding words with a similar meaning using pre-trained GloVe word vectors.
import numpy as np

#Reading the GloVe file and keeping only the words that exist in the lexicon
#As those are the only words a user can search.
#Returns the list of kept words and a matrix with one row of 50 numbers per word (row i belongs to words[i]).
def load_embeddings(path, lexicon):
    words = []
    rows = []
    #Reading the file one line at a time, so the whole 400,000-word file is never in memory.
    with open(path, encoding="utf-8") as f:
        for line in f:
            #Each line is a word followed by 50 numbers, so splitting it at the spaces gives the word first and the numbers after.
            parts = line.split()
            #Skipping blank lines, which would make parts[0] fail.
            if not parts:
                continue
            #Keeping the line only if the word is in the lexicon.
            if parts[0] in lexicon:
                words.append(parts[0])
                rows.append([float(x) for x in parts[1:]])
    #float32 uses half the memory of the default float64, which matters because the embeddings count towards the 2 GB limit.
    vectors = np.array(rows, dtype=np.float32)
    return words, vectors

#Making every vector length 1, so that cosine similarity between two words becomes a plain dot product.
#Cosine similarity compares only the direction of two vectors, so scaling each one to length 1 loses nothing.
def normalize(matrix):
    #The length of each row (word vector). axis=1 means one length per row, and keepdims=True keeps the result as a column of shape (rows, 1) so the division below lines up.
    lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
    #A vector of all zeros has length 0, and dividing by 0 would give nan, so using 1 for those rows leaves them as zeros.
    lengths[lengths == 0] = 1
    #Dividing every number in a row by that row's length.
    return matrix / lengths

#Making a dictionary from each word to its row number, once, so finding a word's vector is a direct lookup and not a slow search through the list.
def build_word_to_row(words):
    return {word: i for i, word in enumerate(words)}

#Finding the words whose vectors are closest to the given word, with their similarity scores (1.0 is identical direction).
#matrix must be normalized, so that a dot product equals cosine similarity.
def similar_words(word, words, matrix, word_to_row, top_n=5):
    #A word with no vector (not in GloVe) has no neighbors.
    if word not in word_to_row:
        return []
    row = word_to_row[word]
    #matrix @ matrix[row] is the dot product of this word's vector with every row at once, giving one score per word.
    scores = matrix @ matrix[row]
    #argsort sorts from lowest to highest, so [::-1] reverses it to highest first. Taking one extra because the word itself is always the best match.
    best = np.argsort(scores)[::-1][:top_n + 1]
    results = []
    for i in best:
        #Skipping the word itself.
        if i == row:
            continue
        results.append((words[i], float(scores[i])))
    return results[:top_n]

def expand(word, words, unit, word_to_row, stopwords=(), lexicon=None, doc_freq=None, n_games=None):
    #Assigning weight 1 to the word user typed.
    #Similar words are added after it with smaller weights.
    result = [(word,1.0)]
    #Asking for 20 neighbors and not just 3, because some will be thrown away by the filters below and enough must be left over.
    #They come back as (neighbor, score) pairs, best score first.
    neighbors = similar_words(word, words, unit, word_to_row, top_n=20)
    for neighbor, score in neighbors:
        #The list already holds the typed word, so 4 items means the word plus 3 neighbors, and no more are needed.
        if len(result) == 4:
            break
         #Skipping weak matches, scores run from 0 to 1, and below 0.7 the words are only loosely related.
        if score < 0.7:
            continue
        #Skipping stopwords such as "the" or "of". They are in nearly every game, so adding them to a query would match almost everything.
        if neighbor in stopwords:
            continue
        #Checking how many games contain this neighbor. 
        #Words in fewer than 5 games add almost nothing.
        #Words in more than 20% of games match too broadly to help.
        if doc_freq is not None:
            count = doc_freq.get(lexicon.get(neighbor), 0)
            if count < 5 or count > 0.2 * n_games:
                continue
        #Halving the score, so a neighbor always weighs less than the word the user actually typed.
        result.append((neighbor, score*0.5))
    return result
    









        
