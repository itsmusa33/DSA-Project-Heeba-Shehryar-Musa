#Handles index loading, searching, autocomplete, discovery, and game uploads for the FastAPI server.
#Keeps 50,000 games under Render's 512 MB limit by streaming CSV rows to spill files,
#splitting into 128 barrels (with only 2 cached in memory), keeping full descriptions on disk,
#and pruning low-frequency words from the autocomplete Trie.

import csv
import ctypes
import gc
import gzip
import heapq
import json
import os
import sys
import tempfile
import threading
import time
import uuid

import psutil

#Allow long Steam descriptions inside single CSV cells without hitting Python's default limit.
try:
    csv.field_size_limit(min(sys.maxsize, 10_000_000))
except OverflowError:
    pass

#Add sibling backend folders to sys.path so indexing, autocomplete, and search can be imported.
_here = os.path.dirname(os.path.abspath(__file__))
_backend_dir = os.path.abspath(os.path.join(_here, ".."))
for _sub in ("indexing", "autocomplete", "search"):
    _folder = os.path.join(_backend_dir, _sub)
    if _folder not in sys.path:
        sys.path.append(_folder)

import barrels
from add_document import IndexState, add_document, add_from_json, add_from_text
from added_games import load_added_games, restore_added_metadata
from document_frequency import DOCUMENT_FREQUENCY_FILE, load_document_frequency, save_document_frequency
from forward_index import count_tokens
from lexicon import add_words_to_lexicon, load_lexicon, save_lexicon
from metadata import (
    DESCRIPTIONS_DATA_FILE,
    DESCRIPTIONS_INDEX_FILE,
    METADATA_FILE,
    build_metadata_chunked,
    load_description_offsets,
    load_metadata,
    read_description,
    record_from_values,
    save_metadata,
)
from ranking import rank_query
from search import SearchEngine, get_query_words
from semantic import load_semantic_resources
from tokenizer import tokenize
from trie import STOPWORDS, build_trie

#Number of barrel files created during a fresh build (128 keeps each file around 1-5 MB).
DEFAULT_N_BARRELS = max(1, int(os.getenv("DSA_N_BARRELS", "128")))
#Maximum number of barrels kept open in barrels._barrel_cache at one time.
DEFAULT_MAX_CACHED_BARRELS = max(1, int(os.getenv("DSA_MAX_CACHED_BARRELS", "2")))
#How often we pause to clear temporary Python objects while reading a large CSV.
DEFAULT_CHUNK_SIZE = max(200, int(os.getenv("DSA_CHUNK_SIZE", "2000")))
#On huge vocabularies (>25k words), only words in at least 5 games go into the Trie.
#This skips one-off typos so the 50k Trie takes ~15 MB instead of ~200 MB.
TRIE_LARGE_LEXICON_THRESHOLD = 25_000
TRIE_MIN_DF_LARGE = max(1, int(os.getenv("DSA_TRIE_MIN_DF", "5")))

#Default field values used only if a search hit has no metadata entry.
_EMPTY_META = {
    "name": "",
    "short_description": "",
    "header_image": "",
    "release_date": "",
    "positive_ratio": 0.0,
    "review_count": 0,
    "recommendations": 0,
    "peak_ccu": 0,
    "genres": [],
    "categories": [],
    "developers": [],
    "publishers": [],
    "is_custom": False,
}


#Runs Python garbage collection and asks Linux (Render) to give freed memory back to the OS.
def _trim_memory():
    gc.collect()
    if os.name != "nt":
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass


#Shares repeated tag strings (like "Action" or "Indie") across all 50,000 games to save RAM.
def _intern_record_lists(record):
    for key in ("genres", "categories", "developers", "publishers"):
        items = record.get(key)
        if items:
            record[key] = [sys.intern(str(item)) for item in items]
    return record


#Indexes a single game into lexicon, doc_freq, metadata, descriptions.dat, and one spill file per barrel.
#Returns the updated byte offset in descriptions.dat.
def _index_game(
    app_id, name, short_desc, raw_desc, extra,
    lexicon, doc_freq, metadata, spill_files, n_barrels, dat_out, idx_out, byte_offset,
):
    if app_id in metadata:
        return byte_offset

    #Tokenize title and body the same way build_index.py does.
    title_tokens = tokenize(str(name or ""))
    body_tokens = tokenize(f"{short_desc or ''} {raw_desc or ''}")
    add_words_to_lexicon(title_tokens, lexicon)
    add_words_to_lexicon(body_tokens, lexicon)
    counts = count_tokens(title_tokens, body_tokens, lexicon)

    #Write postings to disk spill files by barrel (word_id % n_barrels) instead of holding them in RAM.
    for word_id, (t_cnt, b_cnt) in counts.items():
        doc_freq[word_id] = doc_freq.get(word_id, 0) + 1
        spill_files[word_id % n_barrels].write(f"{word_id}\t{app_id}\t{t_cnt}\t{b_cnt}\n")

    rec, clean_desc = record_from_values(
        app_id=app_id, name=name, short_description=short_desc, description=raw_desc, **extra,
    )
    metadata[app_id] = _intern_record_lists(rec)

    #Save full description bytes sequentially on disk and store its offset/length in descriptions.idx.
    if clean_desc:
        encoded = clean_desc.encode("utf-8", errors="replace")
        length = len(encoded)
        dat_out.write(encoded)
        idx_out.write(f"{app_id}\t{byte_offset}\t{length}\n")
        byte_offset += length
    return byte_offset


#Reads one temporary spill file at a time, sorts its postings by app_id, and saves barrel_{i}.json.
def _write_barrels_from_spills(spill_paths, barrels_dir, n_barrels):
    try:
        for b_idx, spill_path in enumerate(spill_paths):
            barrel = {}
            with open(spill_path, "r", encoding="utf-8") as sf:
                for line in sf:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) != 4:
                        continue
                    wid = int(parts[0])
                    barrel.setdefault(wid, []).append([int(parts[1]), int(parts[2]), int(parts[3])])

            #Keep each word's postings sorted by app_id so search intersection works with two pointers.
            for entries in barrel.values():
                entries.sort(key=lambda e: e[0])

            with open(os.path.join(barrels_dir, f"barrel_{b_idx}.json"), "w", encoding="utf-8") as bf:
                json.dump(barrel, bf)

            del barrel
            os.remove(spill_path)
            if b_idx % 16 == 0:
                _trim_memory()

        #barrels.py reads this meta.json to know how many barrels exist in the folder.
        with open(os.path.join(barrels_dir, "meta.json"), "w", encoding="utf-8") as mf:
            json.dump({"n_barrels": n_barrels}, mf)
    finally:
        #Remove any leftover spill files if something stopped partway through.
        for sp in spill_paths:
            if os.path.exists(sp):
                try:
                    os.remove(sp)
                except OSError:
                    pass


#Builds lexicon, document_frequency, barrels, and metadata if any of them are missing on disk.
def _ensure_index(index_dir, csv_path, n_barrels=DEFAULT_N_BARRELS):
    os.makedirs(index_dir, exist_ok=True)
    lexicon_path = os.path.join(index_dir, "lexicon.json")
    df_path = os.path.join(index_dir, DOCUMENT_FREQUENCY_FILE)
    barrels_dir = os.path.join(index_dir, "barrels")
    barrels_ok = os.path.exists(os.path.join(barrels_dir, "meta.json"))
    meta_ok = os.path.exists(os.path.join(index_dir, METADATA_FILE))

    #Check if everything is already built on disk.
    if os.path.exists(lexicon_path) and os.path.exists(df_path) and barrels_ok and meta_ok:
        return

    if not csv_path or not os.path.exists(csv_path):
        raise FileNotFoundError(f"Index files missing in '{index_dir}' and dataset '{csv_path}' not found.")

    #If barrels exist and only metadata.json is missing, build metadata cleanly and return.
    if os.path.exists(lexicon_path) and os.path.exists(df_path) and barrels_ok and not meta_ok:
        build_metadata_chunked(csv_path, index_dir, chunk_size=DEFAULT_CHUNK_SIZE)
        restore_added_metadata(index_dir)
        _trim_memory()
        return

    os.makedirs(barrels_dir, exist_ok=True)
    spill_paths = [os.path.join(barrels_dir, f".spill_{i}.tsv") for i in range(n_barrels)]
    spill_files = [open(p, "w", encoding="utf-8") for p in spill_paths]
    dat_tmp = os.path.join(index_dir, "." + DESCRIPTIONS_DATA_FILE + ".tmp")
    idx_tmp = os.path.join(index_dir, "." + DESCRIPTIONS_INDEX_FILE + ".tmp")

    lexicon, doc_freq, metadata, byte_offset = {}, {}, {}, 0
    opener = gzip.open if str(csv_path).lower().endswith(".csv.gz") else open

    #Pass 1: stream CSV rows one at a time, updating lexicon/metadata and spilling postings to disk.
    try:
        with opener(csv_path, "rt", encoding="utf-8-sig", errors="replace", newline="") as cf, \
             open(dat_tmp, "wb") as dat_out, open(idx_tmp, "w", encoding="utf-8") as idx_out:
            for row_num, row in enumerate(csv.DictReader(cf), start=1):
                raw_id = (row.get("app_id") or "").strip()
                if not raw_id:
                    continue
                try:
                    app_id = int(float(raw_id))
                except ValueError:
                    continue

                extra = {k: row.get(k, d) for k, d in (
                    ("header_image", ""), ("release_date", ""), ("positive", 0), ("negative", 0),
                    ("review_count", 0), ("positive_ratio", None), ("recommendations", 0),
                    ("peak_ccu", 0), ("genres", ""), ("categories", ""), ("developers", ""), ("publishers", ""),
                )}
                byte_offset = _index_game(
                    app_id, row.get("name", ""), row.get("short_description", ""), row.get("description", ""),
                    extra, lexicon, doc_freq, metadata, spill_files, n_barrels, dat_out, idx_out, byte_offset,
                )
                if row_num % DEFAULT_CHUNK_SIZE == 0:
                    gc.collect()

            #Re-apply any games previously added by users so they survive an index rebuild.
            for added in load_added_games(index_dir):
                extra = {
                    "release_date": added.get("release_date", ""),
                    "review_count": 0, "positive_ratio": 0.815, "is_custom": True,
                }
                byte_offset = _index_game(
                    int(added["app_id"]), added.get("name", ""), "", added.get("description", ""),
                    extra, lexicon, doc_freq, metadata, spill_files, n_barrels, dat_out, idx_out, byte_offset,
                )
    finally:
        for sf in spill_files:
            sf.close()

    os.replace(dat_tmp, os.path.join(index_dir, DESCRIPTIONS_DATA_FILE))
    os.replace(idx_tmp, os.path.join(index_dir, DESCRIPTIONS_INDEX_FILE))
    save_metadata(metadata, os.path.join(index_dir, METADATA_FILE))
    save_lexicon(lexicon, lexicon_path)
    save_document_frequency(doc_freq, df_path)

    #Drop build dictionaries before converting spill files so peak RAM stays minimal.
    del lexicon, doc_freq, metadata
    _trim_memory()

    #Pass 2: turn each spill file into one sorted barrel JSON file.
    _write_barrels_from_spills(spill_paths, barrels_dir, n_barrels)
    _trim_memory()


#Finds which sample / full CSV files exist in the repo for the dataset switcher.
def _find_datasets(repo_root, default_index_dir, default_csv_path):
    presets = os.path.join(default_index_dir, "presets")
    raw_50k = os.path.join(repo_root, "data", "raw", "games_top50k.csv")
    gz_50k = os.path.join(repo_root, "data", "sample", "games_top50k.csv.gz")
    env_50k = os.getenv("DSA_FULL_CSV_PATH")
    full_50k = env_50k if (env_50k and os.path.exists(env_50k)) else (raw_50k if os.path.exists(raw_50k) else gz_50k)

    candidates = [
        ("sample_1000", "1K Sample", os.path.join(repo_root, "data", "sample", "sample_1000.csv"), os.path.join(presets, "sample_1000")),
        ("sample_5000", "5K Sample", os.path.join(repo_root, "data", "sample", "sample_5000.csv"), os.path.join(presets, "sample_5000")),
        ("top_50k", "Full 50K", full_50k, default_index_dir),
    ]
    datasets = {
        ds_id: {"id": ds_id, "label": label, "csv_path": csv_p, "index_dir": idx_p}
        for ds_id, label, csv_p, idx_p in candidates if csv_p and os.path.exists(csv_p)
    }

    #Include a custom DSA_CSV_PATH if the user pointed to a file outside the standard folders.
    if default_csv_path and os.path.exists(default_csv_path):
        norm = os.path.abspath(default_csv_path)
        if not any(os.path.abspath(d["csv_path"]) == norm for d in datasets.values()):
            datasets["custom"] = {"id": "custom", "label": os.path.basename(default_csv_path), "csv_path": default_csv_path, "index_dir": default_index_dir}

    if not datasets:
        datasets["default"] = {"id": "default", "label": "Default Index", "csv_path": default_csv_path, "index_dir": default_index_dir}
    return datasets


#One service object loaded at FastAPI startup; holds the lock, state, SearchEngine, and background jobs.
class SearchService:

    def __init__(self, index_dir, glove_path=None, csv_path=None, repo_root=None):
        self.repo_root = repo_root or os.path.abspath(os.path.join(_backend_dir, ".."))
        self.glove_path = glove_path if (glove_path and os.path.exists(glove_path)) else None

        #Cap cached barrels in barrels.py to keep server RAM under 512 MB.
        barrels.MAX_CACHED_BARRELS = DEFAULT_MAX_CACHED_BARRELS

        #RLock prevents FastAPI's worker threads from racing on barrels._barrel_cache or index files.
        self.lock = threading.RLock()
        self.jobs = {}
        self.state = None
        self.semantic = None
        self.engine = None
        self._discover_cache = None

        self.datasets = _find_datasets(self.repo_root, index_dir, csv_path)
        self.active_dataset = self._pick_initial_dataset(csv_path)
        active = self.datasets[self.active_dataset]
        self._load_dataset(active["index_dir"], active["csv_path"])

    def _pick_initial_dataset(self, csv_path):
        if csv_path:
            norm = os.path.abspath(csv_path)
            for ds_id, info in self.datasets.items():
                if info["csv_path"] and os.path.abspath(info["csv_path"]) == norm:
                    return ds_id
        return next(iter(self.datasets))

    #Releases the current dataset before loading a new one so old and new data never overlap in RAM.
    def _clear_active(self):
        self._discover_cache = None
        self.engine = None
        self.semantic = None
        self.state = None
        barrels._barrel_cache.clear()
        barrels._meta_cache.clear()
        _trim_memory()

    #Builds (if missing) and loads one dataset's lexicon, metadata, Trie, and optional GloVe vectors.
    def _load_dataset(self, index_dir, csv_path):
        with self.lock:
            self._clear_active()
            _ensure_index(index_dir, csv_path, n_barrels=DEFAULT_N_BARRELS)

            lexicon = load_lexicon(os.path.join(index_dir, "lexicon.json"))
            doc_freq = load_document_frequency(os.path.join(index_dir, DOCUMENT_FREQUENCY_FILE))
            metadata = load_metadata(index_dir)
            for rec in metadata.values():
                _intern_record_lists(rec)
            offsets = load_description_offsets(index_dir)

            #Skip ultra-rare words when building the 50k Trie to keep autocomplete memory tiny.
            if len(lexicon) > TRIE_LARGE_LEXICON_THRESHOLD:
                trie_lex = {w: wid for w, wid in lexicon.items() if doc_freq.get(wid, 0) >= TRIE_MIN_DF_LARGE}
                trie = build_trie(trie_lex, doc_freq, STOPWORDS)
                del trie_lex
            else:
                trie = build_trie(lexicon, doc_freq, STOPWORDS)

            self.index_dir = index_dir
            self.state = IndexState(lexicon, doc_freq, set(metadata), metadata, trie, index_dir, STOPWORDS, offsets)
            self.semantic = load_semantic_resources(self.glove_path, lexicon) if self.glove_path else None

            self.engine = SearchEngine(index_dir)
            #Point SearchEngine at state's live dicts so newly added games appear in searches right away.
            self.engine.lexicon = self.state.lexicon
            self.engine.document_frequency = self.state.doc_freq
            _trim_memory()

    #Search and ranking
    def search(self, query, mode="hybrid", page=1, limit=12, sort="relevance", genre=None, category=None):
        start = time.perf_counter()
        tokens = get_query_words(query)

        with self.lock:
            ranked = rank_query(
                query=query, engine=self.engine, metadata=self.state.metadata,
                semantic_resources=self.semantic, stopwords=self.state.stopwords, mode=mode, sort_by=sort,
            )

        #Apply optional genre/category filters if the caller requested them.
        if genre:
            g_low = genre.strip().lower()
            ranked = [r for r in ranked if any(g.lower() == g_low for g in self.state.metadata.get(r["app_id"], {}).get("genres", []))]
        if category:
            c_low = category.strip().lower()
            ranked = [r for r in ranked if any(c.lower() == c_low for c in self.state.metadata.get(r["app_id"], {}).get("categories", []))]

        total_results = len(ranked)
        offset = max(0, (page - 1) * limit)
        page_items = ranked[offset : offset + limit]
        top_score = ranked[0]["score"] if ranked and ranked[0]["score"] > 0 else 1.0

        results, expanded_terms = [], []
        for item in page_items:
            app_id = item["app_id"]
            meta = self.state.metadata.get(app_id) or _EMPTY_META
            #Track semantic neighbor terms that matched (words not typed directly in the query).
            for term in item["matched_terms"]:
                if term not in tokens and term not in expanded_terms:
                    expanded_terms.append(term)

            results.append({
                **meta,
                "app_id": app_id,
                "name": meta.get("name") or f"App {app_id}",
                "relevance_score": round(min(1.0, item["score"] / top_score), 4),
                "match_details": {
                    "title_matches": item["title_matches"],
                    "body_matches": item["body_matches"],
                    "matched_terms": item["matched_terms"],
                    "match_type": item["match_type"],
                },
            })

        n_barrels = barrels.get_n_barrels(self.engine.barrels_folder) if self.engine.barrels_folder else 0
        return {
            "query": query,
            "normalizedTokens": tokens,
            "mode": mode if self.semantic else "keyword",
            "expandedTerms": expanded_terms,
            "executionTimeMs": round((time.perf_counter() - start) * 1000, 2),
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

    #Autocomplete (Trie)
    def suggest(self, prefix):
        start = time.perf_counter()
        raw = self.state.trie.suggest(prefix) if self.state and self.state.trie else []
        #Keep highest-ranked order while removing any duplicate word entries.
        return {
            "prefix": prefix,
            "latencyMs": round((time.perf_counter() - start) * 1000, 2),
            "suggestions": list(dict.fromkeys(raw)),
        }

    #Homepage discovery shelves
    def discover(self, shelf_size=12):
        #Return cached shelves when nothing has changed so homepage loads instantly.
        if self._discover_cache is not None:
            return self._discover_cache

        games = self.state.metadata.values()
        #Require >= 50 reviews for Highest Rated so 1-review games do not top the shelf.
        rated_pool = [g for g in games if g.get("review_count", 0) >= 50]
        if len(rated_pool) < shelf_size:
            rated_pool = list(games)

        #Use heapq.nlargest to pick top 12 in one pass instead of sorting all 50,000 games 4 times.
        self._discover_cache = {
            "most_played": heapq.nlargest(shelf_size, games, key=lambda g: (g.get("peak_ccu", 0), g.get("review_count", 0))),
            "highest_rated": heapq.nlargest(shelf_size, rated_pool, key=lambda g: (g.get("positive_ratio", 0.0), g.get("review_count", 0))),
            "most_popular": heapq.nlargest(shelf_size, games, key=lambda g: (g.get("recommendations", 0), g.get("review_count", 0))),
            "recently_released": heapq.nlargest(shelf_size, games, key=lambda g: (g.get("release_date", ""), g.get("review_count", 0))),
        }
        return self._discover_cache

    #Single game detail (reads full description from disk on demand)
    def get_game(self, app_id):
        meta = self.state.metadata.get(app_id)
        if meta is None:
            return None
        full_desc = read_description(self.index_dir, app_id, self.state.desc_offsets or {})
        return {**meta, "description": full_desc or meta.get("short_description", "")}

    #Engine stats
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
            "ramLimitMb": int(os.getenv("DSA_RAM_LIMIT_MB", "512")),
            "trieReady": self.state.trie is not None,
            "embeddingsReady": self.semantic is not None,
        }

    #Dataset catalog and switching
    def get_datasets(self):
        items = []
        for ds_id, info in self.datasets.items():
            idx_dir = info["index_dir"]
            indexed = os.path.exists(os.path.join(idx_dir, "lexicon.json")) and os.path.exists(
                os.path.join(idx_dir, "barrels", "meta.json")
            )
            items.append({"id": ds_id, "label": info["label"], "indexed": indexed})
        return {"active": self.active_dataset, "totalGames": len(self.state.metadata), "datasets": items}

    def select_dataset(self, dataset_id):
        if dataset_id not in self.datasets:
            raise ValueError(f"Unknown dataset '{dataset_id}'.")
        if dataset_id != self.active_dataset:
            info = self.datasets[dataset_id]
            self._load_dataset(info["index_dir"], info["csv_path"])
            self.active_dataset = dataset_id
        return self.get_datasets()

    #Background jobs for adding new games without blocking searches
    def create_job(self, app_id=0):
        job_id = f"job_{uuid.uuid4().hex[:8]}"
        self.jobs[job_id] = {"job_id": job_id, "status": "indexing", "app_id": app_id}
        return job_id

    #Records final success or failure status for a background indexing job.
    def _finish_job(self, job_id, start, app_id=0, error=None):
        if error is not None:
            self.jobs[job_id] = {"job_id": job_id, "status": "failed", "app_id": 0, "error": str(error)}
            return
        self.jobs[job_id] = {
            "job_id": job_id,
            "status": "completed",
            "app_id": app_id,
            "indexingTimeMs": round((time.perf_counter() - start) * 1000, 1),
        }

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
                meta = self.state.metadata.get(app_id)
                if meta is not None:
                    #Preserve optional form metadata fields that add_document leaves at defaults.
                    for key in (
                        "short_description", "header_image", "release_date", "positive_ratio",
                        "review_count", "recommendations", "peak_ccu", "genres", "categories", "developers", "publishers",
                    ):
                        if doc_dict.get(key) not in (None, "", []):
                            meta[key] = doc_dict[key]
                    _intern_record_lists(meta)
                    save_metadata(self.state.metadata, os.path.join(self.index_dir, METADATA_FILE))
                self._discover_cache = None
            self._finish_job(job_id, start, app_id=app_id)
        except Exception as exc:
            self._finish_job(job_id, start, error=exc)

    def run_upload_job(self, job_id, filename, raw_bytes, optional_name=None):
        start = time.perf_counter()
        tmp_path = None
        try:
            ext = os.path.splitext(filename or "")[1].lower()
            if ext not in (".json", ".txt"):
                raise ValueError("Only .json and .txt files are supported.")

            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                if ext == ".txt" and optional_name and optional_name.strip():
                    #add_from_text reads line 1 as the title, so prepend optional_name if supplied.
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
                self._discover_cache = None
            self._finish_job(job_id, start, app_id=app_id)
        except Exception as exc:
            self._finish_job(job_id, start, error=exc)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)


#Allows pre-building the index during Render's build step: python -m backend.api.engine
if __name__ == "__main__":
    repo_root = os.path.abspath(os.path.join(_backend_dir, ".."))
    default_50k = os.path.join(repo_root, "data", "sample", "games_top50k.csv.gz")
    default_1k = os.path.join(repo_root, "data", "sample", "sample_1000.csv")
    csv_target = os.getenv("DSA_CSV_PATH", default_50k if os.path.exists(default_50k) else default_1k)
    idx_target = os.getenv("DSA_INDEX_DIR", os.path.join(repo_root, "data", "index"))

    t0 = time.perf_counter()
    _ensure_index(idx_target, csv_target, n_barrels=DEFAULT_N_BARRELS)
    rss = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    print(f"Prebuilt index in '{idx_target}' from '{csv_target}' in {time.perf_counter() - t0:.2f}s (RSS {rss:.1f} MB)")
