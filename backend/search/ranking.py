#This file ranks search results by relevance using TF-IDF, a title boost,
#semantic neighbor weighting, and the five Steam metadata fields.
#
#How a query is answered:
#1) Each word in the query becomes a small group: the typed word (weight 1.0)
#   plus its similar GloVe words (lower weight) when semantic search is on.
#2) Inside each group we take the UNION (OR): a game matches the group if it
#   contains the typed word OR any of its semantic neighbors.
#3) Across query words we take the INTERSECTION (AND): a game must match every
#   query word's group (so "zombie survival" matches (zombie OR undead) AND (survival OR survive)).
#4) Every matching game gets a text score (TF-IDF with title weight) boosted by
#   its five metadata signals: positive_ratio, review_count, recommendations,
#   peak_ccu, and release_date.
#
#rank_query() at the bottom is the only function other files call; the rest are its helpers.

import math
import os
import sys
from datetime import date

#Adding backend/indexing so this file can reuse get_query_words from search.py.
_here = os.path.dirname(os.path.abspath(__file__))
_indexing_dir = os.path.join(_here, "..", "indexing")
if _indexing_dir not in sys.path:
    sys.path.append(_indexing_dir)

#get_query_words cuts the query into words with the index's tokenizer and drops repeats.
from search import get_query_words
from semantic import expand


#--- Tunable ranking weights (kept at the top so they are easy to adjust) ---

#A match in the game's title counts 4x as much as a match in the description body.
TITLE_WEIGHT = 4.0

#Metadata can boost a game's text relevance score by up to 50%.
#Keeping metadata as a multiplier ensures a popular game with a weak match
#cannot jump ahead of an exact title match.
#Example: text score 4.0 with the best metadata becomes 4.0 * 1.5 = 6.0.
METADATA_BOOST = 0.50

#Weights for the five Steam metadata signals (they add up to 1.0).
W_POSITIVE_RATIO = 0.30
W_REVIEW_COUNT = 0.25
W_RECOMMENDATIONS = 0.15
W_PEAK_CCU = 0.15
W_RECENCY = 0.15

#Reference scale for log-normalizing large Steam counts into 0.0 .. 1.0.
#A count of 100,000 maps to 1.0 and bigger counts are capped at 1.0.
LOG_SCALE_MAX = math.log1p(100_000)

#Half-life in years for release date freshness (a 5-year-old game gets 0.5).
RECENCY_HALF_LIFE_YEARS = 5.0


#Inverse Document Frequency: rare words score higher than common words.
#The +1 smoothing avoids division by zero and keeps IDF positive for every word.
#Example with 1000 games: a word in 1 game gets about 7.2, a word in all 1000 gets 1.0.
def compute_idf(doc_freq_count, total_games):
    n = max(total_games, 1)
    return math.log((n + 1.0) / (doc_freq_count + 1.0)) + 1.0


#Term Frequency with title boost and log damping.
#Using log1p stops a game that repeats a word 50 times from unfairly dominating.
#Example: one title match is about 1.61, one body match about 0.69, 50 body matches only about 3.93.
def compute_tf(title_count, body_count):
    weighted_count = TITLE_WEIGHT * title_count + body_count
    return math.log1p(weighted_count)


#Normalizes a large count (like review_count or peak_ccu) into 0.0 .. 1.0 using log scaling.
#Example: 0 -> 0.0, 1,000 -> about 0.60, 100,000 or more -> 1.0.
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
    #Age 0 -> 1.0, age 5 -> 0.5, age 10 -> 0.33, and so on (it never reaches 0).
    return 1.0 / (1.0 + age_years / RECENCY_HALF_LIFE_YEARS)


#Combines the five Steam metadata fields into a single quality/popularity score in 0.0 .. 1.0.
def compute_metadata_score(game_meta, today=None):
    #A game with no metadata gets 0.0, which means no boost (its text score is left as it is).
    if not game_meta:
        return 0.0

    #positive_ratio is already normalized to 0.0 .. 1.0 by metadata.py.
    pos_ratio = float(game_meta.get("positive_ratio") or 0.0)
    pos_ratio = max(0.0, min(1.0, pos_ratio))

    reviews = _log_norm(game_meta.get("review_count", 0))
    recs = _log_norm(game_meta.get("recommendations", 0))
    ccu = _log_norm(game_meta.get("peak_ccu", 0))
    recency = compute_recency(game_meta.get("release_date", ""), today=today)

    #Weighted sum of the five signals. The weights add up to 1.0, so the result stays in 0.0 .. 1.0.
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
            #expand() returns the typed word first, then similar words, and drops neighbors
            #that no game contains or that appear in almost every game.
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


#Scores all games that match ANY word in a single group (OR inside the group).
#Returns a dict: app_id -> {score, title_matches, body_matches, matched_terms, has_exact, has_semantic}.
#"score" is the best single-term score the game got inside this group (not the sum of the terms).
def _score_group(group, engine, total_games):
    group_hits = {}

    #idx is the position in the group: 0 is always the typed word, 1 and up are semantic neighbors.
    for idx, (term, weight) in enumerate(group):
        #A word that no game contains is not in the lexicon, so we skip it.
        word_id = engine.lexicon.get(term)
        if word_id is None:
            continue

        df = engine.document_frequency.get(word_id, 0)
        idf = compute_idf(df, total_games)
        postings = engine.get_postings(word_id)
        is_exact = (idx == 0)

        for app_id, title_count, body_count in postings:
            tf = compute_tf(title_count, body_count)
            term_score = tf * idf * weight

            if app_id not in group_hits:
                group_hits[app_id] = {
                    "score": term_score,
                    "title_matches": title_count,
                    "body_matches": body_count,
                    "matched_terms": [term],
                    "has_exact": is_exact,
                    "has_semantic": not is_exact,
                }
            else:
                entry = group_hits[app_id]
                #Inside one word group, keep the best score (exact word beats a weaker neighbor)
                #and record which terms matched.
                #(Max instead of a sum, so many synonyms of one word do not inflate the score.)
                if term_score > entry["score"]:
                    entry["score"] = term_score
                entry["title_matches"] += title_count
                entry["body_matches"] += body_count
                if term not in entry["matched_terms"]:
                    entry["matched_terms"].append(term)
                entry["has_exact"] = entry["has_exact"] or is_exact
                entry["has_semantic"] = entry["has_semantic"] or (not is_exact)

    return group_hits


#Sorts ranked results by relevance (default) or by one of the Steam metadata fields.
#Every metadata sort uses the relevance score as a tie-breaker, so equal values stay in relevance order.
def sort_results(results, metadata, sort_by="relevance"):
    if sort_by == "release_date":
        return sorted(
            results,
            #YYYY-MM-DD strings sort correctly as plain text. A game without metadata or a date uses "" and goes last.
            key=lambda r: (metadata.get(r["app_id"], {}).get("release_date") or "", r["score"]),
            reverse=True,
        )
    if sort_by == "positive_ratio":
        return sorted(
            results,
            key=lambda r: (float(metadata.get(r["app_id"], {}).get("positive_ratio") or 0.0), r["score"]),
            reverse=True,
        )
    if sort_by == "review_count":
        return sorted(
            results,
            key=lambda r: (int(metadata.get(r["app_id"], {}).get("review_count") or 0), r["score"]),
            reverse=True,
        )
    if sort_by == "peak_ccu":
        return sorted(
            results,
            key=lambda r: (int(metadata.get(r["app_id"], {}).get("peak_ccu") or 0), r["score"]),
            reverse=True,
        )
    #Default: highest relevance score first, breaking ties by app_id for deterministic order.
    #(With reverse=True, "-app_id" puts the smaller app_id first among equal scores.)
    return sorted(results, key=lambda r: (r["score"], -r["app_id"]), reverse=True)


#Main ranking function.
#Takes a user query, SearchEngine, metadata dict (app_id -> dict), and optional semantic resources.
#Returns a ranked list of result dictionaries ready for the FastAPI endpoint.
#mode: "keyword" = typed words only, anything else = typed words + semantic neighbors.
#sort_by: "relevance" (default), "release_date", "positive_ratio", "review_count" or "peak_ccu".
#Each result has: app_id, score, text_score, metadata_score, title_matches, body_matches,
#matched_terms, match_type. ("today" is only for tests.)
def rank_query(
    query,
    engine,
    metadata,
    semantic_resources=None,
    stopwords=(),
    mode="hybrid",
    sort_by="relevance",
    today=None,
):
    #Cut the raw text into words with the same tokenizer that built the index (repeated words are removed).
    query_words = get_query_words(query)
    #An empty or all-punctuation query has nothing to search for.
    if not query_words:
        return []

    #Use metadata size as total_games (fall back to 1 if metadata is empty).
    total_games = max(len(metadata), 1)

    #Step 1: Expand each query word into a group of [(word, weight), ...].
    groups = build_query_groups(
        query_words,
        engine,
        total_games,
        semantic_resources=semantic_resources,
        stopwords=stopwords,
        mode=mode,
    )

    #Step 2: Score each group (OR inside each group).
    group_results = []
    for group in groups:
        hits = _score_group(group, engine, total_games)
        #If any query word's group matches zero games, the AND result is empty.
        if not hits:
            return []
        group_results.append(hits)

    #Step 3: Intersect across groups (AND), starting from the smallest group for speed.
    #Smallest first keeps every later intersection cheap (this only affects speed, not the result).
    group_results.sort(key=len)
    #common_ids starts as every game in the smallest group, then shrinks to the games found in every group.
    common_ids = set(group_results[0].keys())
    for hits in group_results[1:]:
        common_ids &= hits.keys()
        #Nothing left means no game matches all the query words, so we can stop.
        if not common_ids:
            return []

    #Step 4: Combine text score across all groups and apply the five-signal metadata boost.
    ranked = []
    for app_id in common_ids:
        #Totals for this one game, collected across all query word groups.
        text_score = 0.0
        title_matches = 0
        body_matches = 0
        matched_terms = []
        has_exact = False
        has_semantic = False

        #Every group is guaranteed to contain this app_id, because it survived the intersection.
        for hits in group_results:
            entry = hits[app_id]
            #Adding the group scores means a game matching every query word strongly beats one matching them weakly.
            text_score += entry["score"]
            title_matches += entry["title_matches"]
            body_matches += entry["body_matches"]
            #These flags are True if ANY group matched exactly (or semantically).
            has_exact = has_exact or entry["has_exact"]
            has_semantic = has_semantic or entry["has_semantic"]
            #Collecting the matched words without repeating any, in the order they were found.
            for term in entry["matched_terms"]:
                if term not in matched_terms:
                    matched_terms.append(term)

        #The metadata score is 0.0 .. 1.0 (0.0 when the game has no metadata).
        meta_score = compute_metadata_score(metadata.get(app_id), today=today)
        #Final score = text score * (1.0 to 1.5). Metadata only scales the text score,
        #so metadata alone can never bring a game into the results.
        final_score = text_score * (1.0 + METADATA_BOOST * meta_score)

        #match_type tells the frontend how the game was found:
        #"exact" = only the typed words matched, "semantic" = only similar words matched,
        #"exact_and_semantic" = both kinds of match happened (for example in different query words).
        if has_exact and has_semantic:
            match_type = "exact_and_semantic"
        elif has_exact:
            match_type = "exact"
        else:
            match_type = "semantic"

        #One result per game. The numbers are rounded to 4 decimals to keep the JSON response short and readable.
        ranked.append({
            "app_id": app_id,
            "score": round(final_score, 4),
            "text_score": round(text_score, 4),
            "metadata_score": round(meta_score, 4),
            "title_matches": title_matches,
            "body_matches": body_matches,
            "matched_terms": matched_terms,
            "match_type": match_type,
        })

    #Final ordering. Even when sorting by a metadata field, "score" is still the relevance score shown to the user.
    return sort_results(ranked, metadata, sort_by=sort_by)