# Steam Index

A search engine with 50,000 Steam games, built for the CS-250 Data Structures and Algorithms semester project at NUST SEECS (BESE-2025). Indexes are stored as plain files (no database), and the design follows ideas from the paper "The Anatomy of a Large-Scale Hypertextual Web Search Engine".

**Team:** Muhammad Musa Bin Mansha, Heeba Aamir, Shehryar Khalid

## What it does

- Keyword search over one or several words (every word must match, in any position)
- Semantic search: related words from pre-trained GloVe vectors are added to the query with a lower weight
- Ranking by title and body matches, rarity of each word, and Steam metadata
- Autocomplete from a Trie, with a precomputed top 5 at every prefix
- Adding new games while the system runs, from a JSON file, a text file, or a form
- A React front end with discovery shelves, search, detail pages and an Add game window

## Tools

| Tool | Purpose |
|---|---|
| Python 3.11 or newer | Indexing, search, ranking, semantic search, autocomplete |
| pandas (installs numpy) | Reading the dataset, vector math |
| pytest | Running the tests |
| Node.js 20 or newer and npm | Building and running the front end |
| React, TypeScript, Vite, Tailwind CSS | The user interface |
| Git | Version control |

There is no `requirements.txt` yet. For now: `python -m pip install pandas pytest`.

## Project structure

| Path | Purpose |
|---|---|
| `backend/indexing/tokenizer.py` | Turns text into clean lowercase words |
| `backend/indexing/lexicon.py` | Word to unique ID, IDs never renumbered |
| `backend/indexing/forward_index.py` | Per game: word IDs with title and body counts |
| `backend/indexing/inverted_index.py` | Per word: games containing it, sorted by `app_id` |
| `backend/indexing/barrels.py` | Splits the inverted index into 32 files, loads one on demand, LRU cache, updates for new games |
| `backend/indexing/document_frequency.py` | Number of games containing each word |
| `backend/indexing/metadata.py` | Game details (name, image, ratings, dates) and full descriptions kept on disk |
| `backend/indexing/search.py` | Single and multi-word search by intersecting sorted lists |
| `backend/indexing/add_document.py` | Adds a new game to every structure (JSON, text, form) |
| `backend/indexing/added_games.py` | Log of added games so a rebuild can bring them back |
| `backend/indexing/server_state.py` | `load_state()` loads everything the server needs once at start |
| `backend/indexing/build_index.py` | One command that builds every index file |
| `backend/indexing/export_sample.py` | Makes a small sample CSV for testing |
| `backend/search/semantic.py` | GloVe loading, cosine similarity, query expansion |
| `backend/search/ranking.py` | `rank_query()`, the scoring function |
| `backend/autocomplete/trie.py` | Trie with the stopword cap and `build_trie()` |
| `frontend/` | React and TypeScript user interface |
| `data/` | Datasets and generated indexes (not committed, see below) |

Each `test_*.py` file sits next to the code it tests.

## Dataset

A 50,000-game subset of the [Steam Games Dataset](https://huggingface.co/datasets/FronkonGames/steam-games-dataset) by Fronkon Games (MIT license). Game text and images belong to their publishers on Steam. They are used only for this course project, cover images are loaded from Steam's own servers and not copied, and credit is shown in the page footer.

The file is not in the repository. Put it at:

```
data/raw/games_top50k.csv
```

Required columns: `app_id`, `name`, `short_description`, `description`. Metadata also uses `header_image`, `release_date`, `positive`, `negative`, `review_count`, `positive_ratio`, `recommendations`, `peak_ccu`, `genres`, `categories`, `developers` and `publishers`.

## Backend setup (Windows)

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install pandas pytest
```

On Mac or Linux, activate with `source .venv/bin/activate`. If your machine blocks `pip.exe`, use `python -m pip` and `python -m pytest`.

### Build the indexes

From `backend/indexing`:

```
cd backend/indexing
python build_index.py --input ../../data/raw/games_top50k.csv --out ../../data/index
```

This tokenizes every game once, then writes the lexicon, forward index, inverted index, barrels and metadata into `data/index/`. On the full dataset it prints 50000 games, 138971 words and 32 barrels. For a quick check use a sample:

```
python build_index.py --input ../../data/sample/sample_1000.csv --out ../../data/sample_out_1000
```

`data/sample/` contains `sample_1000.csv` and `sample_5000.csv`.

**Always rebuild everything in one run.** Word IDs are assigned in first-seen order, so index files from different runs do not match each other and give wrong results without any error. Delete an old `document_frequency.json` before rebuilding.

If games were added through `add_document`, they are saved in `added_games.jsonl` inside the index folder, and `build_index.py` restores them when you rebuild into the same folder.

### Semantic search data

Download the GloVe 6B 50-dimension vectors (`glove.6B.50d.txt`) and place the file at `data/embeddings/glove.6B.50d.txt`. GloVe is released under the Public Domain Dedication and License v1.0 (Pennington, Socher and Manning, Stanford NLP). The file is too large for GitHub and is ignored by git.

### Load everything for a server

```python
from server_state import load_state
state, semantic = load_state("../../data/index", "../../data/embeddings/glove.6B.50d.txt")
```

This takes about 12 seconds on a laptop, so do it once at server start. It builds the Trie, loads the metadata and the embeddings, and returns an `IndexState` used for adding games.

### Run the tests

Run in each folder:

```
cd backend/indexing && python -m pytest
cd ../autocomplete && python -m pytest
cd ../search && python -m pytest
```

## Front end setup

```
cd frontend
npm install
npm run dev
```

The page opens at `http://localhost:5173`. It calls the API at `http://localhost:8000` unless `VITE_API_BASE_URL` is set. Optional switches in a `.env` file: `VITE_FEATURE_AUTOCOMPLETE`, `VITE_FEATURE_SEMANTIC_SEARCH`, `VITE_FEATURE_DYNAMIC_INDEXING`, `VITE_FEATURE_ENGINE_TELEMETRY` (set to `false` to turn a feature off).

### Endpoints the front end expects

The user interface is written against these routes. They must be provided by the API server, which is not in this repository yet.

| Route | Purpose |
|---|---|
| `GET /api/search` | `q`, `mode` (keyword, semantic, hybrid), `page`, `limit`, `sort`, `genre`, `category` |
| `GET /api/suggest?q=` | Autocomplete suggestions |
| `GET /api/discover` | Most played, highest rated, most popular, recently released |
| `GET /api/games/{app_id}` | Full record of one game |
| `POST /api/documents/manual` | Add a game from the form |
| `POST /api/documents/upload` | Upload a `.json` or `.txt` file |
| `GET /api/documents/status/{job_id}` | Progress of an add |
| `GET /api/stats`, `GET /api/datasets`, `POST /api/datasets/select` | Engine information and dataset switching |

## User manual

- **Search:** type words and press Enter or Search. Every word must appear in a game, in any order. Press `/` to jump to the box.
- **Suggestions:** while typing, up to five completions of the last word appear. Use the arrow keys, Tab or Enter, or click one.
- **Mode:** Keyword uses your exact words, Semantic adds related words, Hybrid ranks exact matches first and adds related ones.
- **Sort:** Relevance, Release Date, Positive Ratio, Review Count or Peak CCU.
- **Discover:** with no query, the home page shows scrolling shelves of popular games. Click a game for its detail page.
- **Add game:** opens a window with three tabs: Manual Entry, Upload JSON and Upload TXT. After adding, the game is searchable through the notification's Search now link.

## How the search engine works

**Tokenizer.** Decodes HTML entities, removes tags and URLs, turns curly quotes and dashes into plain characters, lowercases, removes accents, and splits on anything that is not a letter or digit. Single letters and tokens longer than 25 characters are dropped. Stopwords are kept so a query like "data structures and algorithms" can match every word. Documents and queries go through the same function.

**Lexicon.** A dictionary from word to ID. IDs are never renumbered, so new words can be added later without changing old ones.

**Forward index.** For each game, a map from word ID to `[title_count, body_count]`.

**Inverted index.** For each word ID, a list of `[app_id, title_count, body_count]` sorted by `app_id`, so lists can be merged in one pass.

**Barrels.** The inverted index is divided into 32 files. A word is stored in barrel `word_id % 32`. A range rule (`word_id // size`) was measured first and put 78% of all postings in one barrel, because common words get the lowest IDs. Modulo spreads them, so the biggest barrel is under twice the smallest (3.0 to 5.6 MB each). `meta.json` records the barrel count so search and build always agree. An LRU cache keeps the 8 most recently used barrels in memory.

**Document frequency.** The number of games containing each word. It is used by ranking, by autocomplete and by the semantic filters.

**Search.** The query is tokenized, and each word is looked up through its barrel. Multi-word queries start with the rarest word and intersect the lists with a two-pointer merge.

**Semantic expansion.** Word vectors are loaded only for words in the lexicon and scaled to length 1, so cosine similarity is a dot product. For each query word, up to 3 neighbors are added when their similarity is at least 0.7, they are not stopwords, and they appear in between 5 games and 20% of all games. The typed word has weight 1.0 and a neighbor has half its similarity score.

**Ranking.** For each query word a game gets a TF-IDF score, where the title counts four times as much as the body, and the best neighbor score is used inside a group. Scores add up across query words. Metadata can then raise the score by at most 50%, so popularity cannot bring in a game that does not match. The metadata score combines positive ratio, review count, recommendations, peak players (all log scaled) and release date.

**Autocomplete.** A Trie stores the lexicon. Every node keeps its 5 best words by document frequency, plus the best 2 stopwords kept apart so words like "the" cannot fill all slots. A lookup walks the typed prefix and reads a stored list, so it takes about 0.002 to 0.005 ms.

**Adding a game.** One lock covers the whole add, and searches never take it. The game is tokenized, new words get the next free IDs, and the files are saved in this order: lexicon, the affected barrels (each written through a temporary file and swapped in at once), document frequency, description and metadata, then the log. A marker file `adding.json` exists while an add is running, and a warning is shown at start-up if one is left over. Rejected cases (empty title, an `app_id` that already exists) change nothing. Added games get review count 0, positive ratio 0.815 (the dataset median) and today's date.

## Measured results (50,000 games, one laptop)

| Measurement | Result |
|---|---|
| Full index build | about 1 to 2 minutes |
| Lookup of one word, barrel not cached | 101 to 165 ms |
| Lookup of one word, cached | about 0.01 ms |
| Five-word query, nothing cached | about 680 ms (worst case) |
| Adding one game | 6 to 11 s |
| Autocomplete lookup | 0.002 to 0.005 ms |
| Memory with everything loaded and 8 barrels cached | about 711 MB |
| Loading the server state | about 12 s |

## Credits and licenses

- Game data: [FronkonGames/steam-games-dataset](https://github.com/FronkonGames/steam-games-dataset) (MIT)
- Word vectors: [GloVe](https://nlp.stanford.edu/projects/glove/), Stanford NLP (Public Domain Dedication and License v1.0)
- Game text and cover art belong to their publishers on [Steam](https://store.steampowered.com/)
