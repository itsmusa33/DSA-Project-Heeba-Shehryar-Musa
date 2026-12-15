#This file connects the existing backend modules (index, trie, semantic search,
#ranking, metadata, and dynamic game addition) into one SearchService class.
#Keeping all index logic here makes the FastAPI routes in app.py short and easy to read.

import gc
import os
import sys
import tempfile
import threading
import time
import uuid

import pandas as pd
import psutil

#Add the existing backend folders to sys.path so teammates' modules can be imported unchanged.
_here = os.path.dirname(os.path.abspath(__file__))
_backend_dir = os.path.abspath(os.path.join(_here, ".."))
for _sub in ("indexing", "autocomplete", "search"):
    _folder = os.path.join(_backend_dir, _sub)
    if _folder not in sys.path:
        sys.path.append(_folder)

import barrels
from add_document import add_document, add_from_json, add_from_text
from added_games import load_added_games, restore_added_metadata
from build_index import load_games, tokenize_games
from forward_index import build_forward_index_from_tokens, save_forward_index
from inverted_index import build_inverted_index, save_inverted_index
from lexicon import build_lexicon_from_tokens, save_lexicon
from metadata import METADATA_FILE, build_metadata_chunked, read_description, save_metadata
from ranking import rank_query
from search import SearchEngine, get_query_words
from server_state import load_state


#Builds the index files (lexicon, barrels, metadata) automatically if they do not exist yet.
#This lets a fresh clone or Render deploy build its index on first startup without manual commands.
def _ensure_index(index_dir, csv_path):
    os.makedirs(index_dir, exist_ok=True)
    lexicon_ok = os.path.exists(os.path.join(index_dir, "lexicon.json"))
    barrels_ok = os.path.exists(os.path.join(index_dir, "barrels", "meta.json"))
    meta_ok = os.path.exists(os.path.join(index_dir, METADATA_FILE))

    #Nothing to build if all required index files are already on disk.
    if lexicon_ok and barrels_ok and meta_ok:
        return

    if not csv_path or not os.path.exists(csv_path):
        raise FileNotFoundError(
            f"Index files missing in '{index_dir}' and CSV '{csv_path}' was not found."
        )

    #If lexicon or barrels are missing, run the full index build using the existing indexing functions.
    if not (lexicon_ok and barrels_ok):
        df = load_games(csv_path)

        #Restore any games the user previously added so they survive a rebuild.
        added = load_added_games(index_dir)
        if added:
            extra = pd.DataFrame(added)
            extra["short_description"] = ""
            extra = extra[~extra["app_id"].isin(df["app_id"])]
            if not extra.empty:
                df = pd.concat([df, extra], ignore_index=True)

        game_tokens = tokenize_games(df)
        token_lists = [tokens for pair in game_tokens.values() for tokens in pair]
        lexicon = build_lexicon_from_tokens(token_lists)
        forward_index = build_forward_index_from_tokens(game_tokens, lexicon)
        inverted_index = build_inverted_index(forward_index)
        barrel_list = barrels.split_into_barrels(inverted_index, barrels.N_BARRELS)

        save_lexicon(lexicon, os.path.join(index_dir, "lexicon.json"))
        save_forward_index(forward_index, os.path.join(index_dir, "forward_index.json"))
        save_inverted_index(inverted_index, os.path.join(index_dir, "inverted_index.json"))
        barrels.save_barrels(barrel_list, os.path.join(index_dir, "barrels"))

        #Drop temporary build dictionaries right away to keep startup RAM low.
        del df, game_tokens, token_lists, lexicon, forward_index, inverted_index, barrel_list
        gc.collect()

    #Build compact metadata.json and disk descriptions if missing.
    if not meta_ok or not (lexicon_ok and barrels_ok):
        build_metadata_chunked(csv_path, index_dir)
        restore_added_metadata(index_dir)
        gc.collect()


class SearchService:
    #Loads all search structures once at startup and holds a thread lock for safe concurrent requests.
    def __init__(self, index_dir, glove_path=None, csv_path=None, repo_root=None):
        self.repo_root = repo_root or os.path.abspath(os.path.join(_backend_dir, ".."))
        self.default_index_dir = index_dir
        self.glove_path = glove_path if (glove_path and os.path.exists(glove_path)) else None

        #Allow reducing MAX_CACHED_BARRELS via environment variable (useful for Render's 512 MB cap).
        max_cached = os.getenv("DSA_MAX_CACHED_BARRELS")
        if max_cached:
            barrels.MAX_CACHED_BARRELS = max(1, int(max_cached))

        #RLock ensures FastAPI worker threads never collide inside barrels._barrel_cache
        #or while writing an added game to disk.
        self.lock = threading.RLock()

        #In-memory dictionary of background indexing jobs: job_id -> status dict.
        self.jobs = {}

        #Catalog available datasets (1,000-game sample, 5,000-game sample, and optional 50k CSV).
        self.datasets = self._discover_datasets(index_dir, csv_path)
        self.active_dataset = self._pick_initial_dataset(csv_path)

        #Load the selected dataset's index, trie, metadata, and optional GloVe embeddings.
        active_info = self.datasets[self.active_dataset]
        self._load_dataset(active_info["index_dir"], active_info["csv_path"])

    #Finds which Steam CSV files exist in the project so the user can switch samples if desired.
    def _discover_datasets(self, default_index_dir, default_csv_path):
        datasets = {}
        sample_1k = os.path.join(self.repo_root, "data", "sample", "sample_1000.csv")
        sample_5k = os.path.join(self.repo_root, "data", "sample", "sample_5000.csv")
        full_50k = os.getenv("DSA_FULL_CSV_PATH") or os.path.join(
            self.repo_root, "data", "raw", "games_top50k.csv"
        )

        if os.path.exists(sample_1k):
            datasets["sample_1000"] = {
                "id": "sample_1000",
                "label": "1,000 Games Sample",
                "csv_path": sample_1k,
                "index_dir": default_index_dir,
            }
        if os.path.exists(sample_5k):
            datasets["sample_5000"] = {
                "id": "sample_5000",
                "label": "5,000 Games Sample",
                "csv_path": sample_5k,
                "index_dir": os.path.join(self.repo_root, "data", "sample_out_5000"),
            }
        if full_50k and os.path.exists(full_50k):
            datasets["full_50k"] = {
                "id": "full_50k",
                "label": "Full 50,000 Games",
                "csv_path": full_50k,
                "index_dir": os.path.join(default_index_dir, "full_50k"),
            }

        #If a custom CSV path was passed via environment variable, ensure it is in the catalog.
        if default_csv_path and os.path.exists(default_csv_path):
            norm_default = os.path.abspath(default_csv_path)
            already_listed = any(
                os.path.abspath(d["csv_path"]) == norm_default for d in datasets.values()
            )
            if not already_listed:
                datasets["custom"] = {
                    "id": "custom",
                    "label": os.path.basename(default_csv_path),
                    "csv_path": default_csv_path,
                    "index_dir": default_index_dir,
                }

        #Always keep at least one fallback entry pointing to default_index_dir.
        if not datasets:
            datasets["default"] = {
                "id": "default",
                "label": "Default Index",
                "csv_path": default_csv_path,
                "index_dir": default_index_dir,
            }

        return datasets

    def _pick_initial_dataset(self, default_csv_path):
        if default_csv_path:
            norm = os.path.abspath(default_csv_path)
            for key, info in self.datasets.items():
                if info["csv_path"] and os.path.abspath(info["csv_path"]) == norm:
                    return key
        return next(iter(self.datasets))

    #Loads (or builds, if needed) the index for the chosen directory into memory.
    def _load_dataset(self, index_dir, csv_path):
        with self.lock:
            barrels._barrel_cache.clear()
            _ensure_index(index_dir, csv_path)
            self.index_dir = index_dir
            self.state, self.semantic = load_state(index_dir, glove_path=self.glove_path)
            self.engine = SearchEngine(index_dir)
            #Share the same live dictionaries between IndexState and SearchEngine so newly added
            #games become searchable immediately without restarting the server.
            self.engine.lexicon = self.state.lexicon
            self.engine.document_frequency = self.state.doc_freq
            gc.collect()

    #--- 1. Search + Ranking ---
    def search(self, query, mode="hybrid", page=1, limit=12, sort="relevance", genre=None, category=None):
        start = time.perf_counter()
        tokens = get_query_words(query)

        with self.lock:
            ranked = rank_query(
                query=query,
                engine=self.engine,
                metadata=self.state.metadata,
                semantic_resources=self.semantic,
                stopwords=self.state.stopwords,
                mode=mode,
                sort_by=sort,
            )

        #Apply optional genre/category filters if supplied.
        if genre:
            g_low = genre.strip().lower()
            ranked = [
                r for r in ranked
                if any(g.lower() == g_low for g in self.state.metadata.get(r["app_id"], {}).get("genres", []))
            ]
        if category:
            c_low = category.strip().lower()
            ranked = [
                r for r in ranked
                if any(c.lower() == c_low for c in self.state.metadata.get(r["app_id"], {}).get("categories", []))
            ]

        total_results = len(ranked)
        offset = max(0, (page - 1) * limit)
        page_items = ranked[offset : offset + limit]

        #Normalize scores into 0.0 .. 1.0 relative to the highest-scoring match.
        top_score = ranked[0]["score"] if ranked and ranked[0]["score"] > 0 else 1.0

        results = []
        expanded_terms = []
        for item in page_items:
            app_id = item["app_id"]
            meta = self.state.metadata.get(app_id, {})

            #Track any semantic neighbor words that helped match results on this page.
            for term in item["matched_terms"]:
                if term not in tokens and term not in expanded_terms:
                    expanded_terms.append(term)

            results.append({
                "app_id": app_id,
                "name": meta.get("name", f"App {app_id}"),
                "short_description": meta.get("short_description", ""),
                "header_image": meta.get("header_image", ""),
                "release_date": meta.get("release_date", ""),
                "positive_ratio": meta.get("positive_ratio", 0.0),
                "review_count": meta.get("review_count", 0),
                "recommendations": meta.get("recommendations", 0),
                "peak_ccu": meta.get("peak_ccu", 0),
                "genres": meta.get("genres", []),
                "categories": meta.get("categories", []),
                "developers": meta.get("developers", []),
                "publishers": meta.get("publishers", []),
                "is_custom": meta.get("is_custom", False),
                "relevance_score": round(min(1.0, item["score"] / top_score), 4),
                "match_details": {
                    "title_matches": item["title_matches"],
                    "body_matches": item["body_matches"],
                    "matched_terms": item["matched_terms"],
                    "match_type": item["match_type"],
                },
            })

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        n_barrels = barrels.get_n_barrels(self.engine.barrels_folder) if self.engine.barrels_folder else 0

        return {
            "query": query,
            "normalizedTokens": tokens,
            "mode": mode,
            "expandedTerms": expanded_terms,
            "executionTimeMs": elapsed_ms,
            "totalResults": total_results,
            "page": page,
            "limit": limit,
            "telemetry": {
                "nBarrels": n_barrels,
                "maxCachedBarrels": barrels.MAX_CACHED_BARRELS,
                "cachedBarrelsCount": len(barrels._barrel_cache),
                "barrelsAccessed": [],
            },
            "results": results,
        }

    #--- 2. Autocomplete (In-Memory Trie) ---
    def suggest(self, prefix):
        start = time.perf_counter()
        raw = self.state.trie.suggest(prefix) if self.state.trie else []
        #Remove any duplicates while keeping the highest-frequency order.
        suggestions = list(dict.fromkeys(raw))
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "prefix": prefix,
            "latencyMs": elapsed_ms,
            "suggestions": suggestions,
        }

    #--- 3. Homepage Discovery Shelves ---
    def discover(self, shelf_size=12):
        games = list(self.state.metadata.values())

        most_played = sorted(games, key=lambda g: g.get("peak_ccu", 0), reverse=True)[:shelf_size]
        #Require at least 50 reviews for "Highest Rated" so a 1-review game does not win the shelf.
        rated_pool = [g for g in games if g.get("review_count", 0) >= 50] or games
        highest_rated = sorted(
            rated_pool,
            key=lambda g: (g.get("positive_ratio", 0.0), g.get("review_count", 0)),
            reverse=True,
        )[:shelf_size]
        most_popular = sorted(
            games,
            key=lambda g: (g.get("recommendations", 0), g.get("review_count", 0)),
            reverse=True,
        )[:shelf_size]
        recently_released = sorted(
            games,
            key=lambda g: g.get("release_date", ""),
            reverse=True,
        )[:shelf_size]

        return {
            "most_played": most_played,
            "highest_rated": highest_rated,
            "most_popular": most_popular,
            "recently_released": recently_released,
        }

    #--- 4. Single Game Detail (loads full description from disk on demand) ---
    def get_game(self, app_id):
        meta = self.state.metadata.get(app_id)
        if meta is None:
            return None
        full_desc = read_description(self.index_dir, app_id, self.state.desc_offsets or {})
        detail = dict(meta)
        detail["description"] = full_desc or meta.get("short_description", "")
        return detail

    #--- 5. Engine Stats ---
    def stats(self):
        rss_mb = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
        n_barrels = barrels.get_n_barrels(self.engine.barrels_folder) if self.engine.barrels_folder else 0
        return {
            "totalGames": len(self.state.metadata),
            "lexiconSize": len(self.state.lexicon),
            "nBarrels": n_barrels,
            "cachedBarrels": len(barrels._barrel_cache),
            "maxCachedBarrels": barrels.MAX_CACHED_BARRELS,
            "ramUsageMb": round(rss_mb, 1),
            "ramLimitMb": 2048,
            "trieReady": self.state.trie is not None,
            "embeddingsReady": self.semantic is not None,
        }

    #--- 6. Dataset Catalog & Switching ---
    def get_datasets(self):
        items = []
        for ds_id, info in self.datasets.items():
            idx_dir = info["index_dir"]
            indexed = os.path.exists(os.path.join(idx_dir, "lexicon.json")) and os.path.exists(
                os.path.join(idx_dir, "barrels", "meta.json")
            )
            items.append({"id": ds_id, "label": info["label"], "indexed": indexed})
        return {
            "active": self.active_dataset,
            "totalGames": len(self.state.metadata),
            "datasets": items,
        }

    def select_dataset(self, dataset_id):
        if dataset_id not in self.datasets:
            raise ValueError(f"Unknown dataset '{dataset_id}'.")
        if dataset_id != self.active_dataset:
            info = self.datasets[dataset_id]
            self._load_dataset(info["index_dir"], info["csv_path"])
            self.active_dataset = dataset_id
        return self.get_datasets()

    #--- 7. Non-Blocking Background Jobs for Adding New Games ---
    def create_job(self, app_id=0):
        job_id = f"job_{uuid.uuid4().hex[:8]}"
        self.jobs[job_id] = {
            "job_id": job_id,
            "status": "indexing",
            "app_id": app_id,
        }
        return job_id

    def run_manual_job(self, job_id, doc_dict):
        start = time.perf_counter()
        try:
            record = {
                "title": doc_dict.get("name", ""),
                "body": f"{doc_dict.get('short_description', '')} {doc_dict.get('description', '')}".strip(),
                "app_id": doc_dict.get("app_id"),
            }
            with self.lock:
                app_id = add_document(self.state, record)
                #Copy optional metadata fields submitted in the form onto the stored metadata entry.
                meta = self.state.metadata.get(app_id)
                if meta is not None:
                    for key in (
                        "short_description",
                        "header_image",
                        "release_date",
                        "positive_ratio",
                        "review_count",
                        "recommendations",
                        "peak_ccu",
                        "genres",
                        "categories",
                        "developers",
                        "publishers",
                    ):
                        val = doc_dict.get(key)
                        if val not in (None, "", []):
                            meta[key] = val
                    save_metadata(self.state.metadata, os.path.join(self.index_dir, METADATA_FILE))

            self.jobs[job_id] = {
                "job_id": job_id,
                "status": "completed",
                "app_id": app_id,
                "indexingTimeMs": round((time.perf_counter() - start) * 1000, 1),
            }
        except Exception as exc:
            self.jobs[job_id] = {
                "job_id": job_id,
                "status": "failed",
                "app_id": 0,
                "error": str(exc),
            }

    def run_upload_job(self, job_id, filename, raw_bytes, optional_name=None):
        start = time.perf_counter()
        tmp_path = None
        try:
            ext = os.path.splitext(filename or "")[1].lower()
            if ext not in (".json", ".txt"):
                raise ValueError("Only .json and .txt files are supported.")

            #Write uploaded bytes to a temp file so add_from_json / add_from_text can validate and parse it.
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                if ext == ".txt" and optional_name and optional_name.strip():
                    #Use the optional title field as the first line when provided by the user.
                    tmp.write((optional_name.strip() + "\n").encode("utf-8"))
                tmp.write(raw_bytes)
                tmp_path = tmp.name

            with self.lock:
                if ext == ".json":
                    added, rejected = add_from_json(self.state, tmp_path)
                    if not added:
                        raise ValueError("; ".join(rejected) or "No valid games found in JSON file.")
                    app_id = added[-1]
                else:
                    app_id = add_from_text(self.state, tmp_path)

            self.jobs[job_id] = {
                "job_id": job_id,
                "status": "completed",
                "app_id": app_id,
                "indexingTimeMs": round((time.perf_counter() - start) * 1000, 1),
            }
        except Exception as exc:
            self.jobs[job_id] = {
                "job_id": job_id,
                "status": "failed",
                "app_id": 0,
                "error": str(exc),
            }
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
