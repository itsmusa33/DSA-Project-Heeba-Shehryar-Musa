#This file ranks search results by relevance.
#It starts with the text scoring part: TF-IDF with a title boost.

import math

#--- Tunable ranking weights (kept at the top so they are easy to adjust) ---

#A match in the game's title counts 4x as much as a match in the description body.
TITLE_WEIGHT = 4.0

#Inverse Document Frequency: rare words score higher than common words.
#The +1 smoothing avoids division by zero and keeps IDF positive for every word.
def compute_idf(doc_freq_count, total_games):
    n = max(total_games, 1)
    return math.log((n + 1.0) / (doc_freq_count + 1.0)) + 1.0

#Term Frequency with title boost and log damping.
#Using log1p stops a game that repeats a word 50 times from unfairly dominating.
def compute_tf(title_count, body_count):
    weighted_count = TITLE_WEIGHT * title_count + body_count
    return math.log1p(weighted_count)