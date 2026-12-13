#This file ranks search results by relevance using TF-IDF, a title boost,
#semantic neighbor weighting, and the five Steam metadata fields.

import math
from datetime import date

from semantic import expand


#--- Tunable ranking weights (kept at the top so they are easy to adjust) ---

#A match in the game's title counts 4x as much as a match in the description body.
TITLE_WEIGHT = 4.0

#Metadata can boost a game's text relevance score by up to 50%.
#Keeping metadata as a multiplier ensures a popular game with a weak match
#cannot jump ahead of an exact title match.
METADATA_BOOST = 0.50

#Weights for the five Steam metadata signals (they add up to 1.0).
W_POSITIVE_RATIO = 0.30
W_REVIEW_COUNT = 0.25
W_RECOMMENDATIONS = 0.15
W_PEAK_CCU = 0.15
W_RECENCY = 0.15

#Reference scale for log-normalizing large Steam counts into 0.0 .. 1.0.
LOG_SCALE_MAX = math.log1p(100_000)

#Half-life in years for release date freshness (a 5-year-old game gets 0.5).
RECENCY_HALF_LIFE_YEARS = 5.0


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


#Normalizes a large count (like review_count or peak_ccu) into 0.0 .. 1.0 using log scaling.
def _log_norm(value):
    if not value or value <= 0:
        return 0.0
    return min(1.0, math.log1p(value) / LOG_SCALE_MAX)


#Converts a YYYY-MM-DD release date string into a freshness score from 0.0 to 1.0.
#Newer games score closer to 1.0; missing or unreadable dates get a neutral 0.5.
def compute_recency(release_date, today=None):
    if not release_date:
        return 0.5
    text = str(release_date).strip()
    try:
        #Read full ISO date (YYYY-MM-DD) when present, otherwise fall back to just the year.
        if len(text) >= 10:
            rel = date.fromisoformat(text[:10])
        else:
            rel = date(int(text[:4]), 1, 1)
    except (ValueError, TypeError):
        return 0.5

    ref = today or date.today()
    age_years = max(0.0, (ref - rel).days / 365.25)
    return 1.0 / (1.0 + age_years / RECENCY_HALF_LIFE_YEARS)


#Combines the five Steam metadata fields into a single quality/popularity score in 0.0 .. 1.0.
def compute_metadata_score(game_meta, today=None):
    if not game_meta:
        return 0.0

    #positive_ratio is already normalized to 0.0 .. 1.0 by metadata.py.
    pos_ratio = float(game_meta.get("positive_ratio") or 0.0)
    pos_ratio = max(0.0, min(1.0, pos_ratio))

    reviews = _log_norm(game_meta.get("review_count", 0))
    recs = _log_norm(game_meta.get("recommendations", 0))
    ccu = _log_norm(game_meta.get("peak_ccu", 0))
    recency = compute_recency(game_meta.get("release_date", ""), today=today)

    return (
        W_POSITIVE_RATIO * pos_ratio
        + W_REVIEW_COUNT * reviews
        + W_RECOMMENDATIONS * recs
        + W_PEAK_CCU * ccu
        + W_RECENCY * recency
    )


#Builds one expansion group per query word: [(word, weight), ...].
#When mode is "keyword" or semantic_resources is None, each group only has the typed word at weight 1.0.
def build_query_groups(query_words, engine, total_games, semantic_resources=None, stopwords=(), mode="hybrid"):
    groups = []
    use_semantic = (mode != "keyword") and (semantic_resources is not None)

    for word in query_words:
        if use_semantic:
            words_list, unit_matrix, word_to_row = semantic_resources
            group = expand(
                word,
                words_list,
                unit_matrix,
                word_to_row,
                stopwords=stopwords,
                lexicon=engine.lexicon,
                doc_freq=engine.document_frequency,
                n_games=total_games,
            )
        else:
            group = [(word, 1.0)]
        groups.append(group)

    return groups