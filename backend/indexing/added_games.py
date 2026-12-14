import json
import os

from metadata import (record_from_values, load_metadata, save_metadata,
                      load_description_offsets, append_description, METADATA_FILE)

#The log of games added by users. One JSON line per game, in the index folder next to the other index files.
ADDED_FILE = "added_games.jsonl"

#Appending one accepted game to the log, so a rebuild of the index can bring it back.
#Only what the build needs is stored: the app id, the title (as name), the text (as description) and the release date.
def append_added_game(index_dir, app_id, record, release_date):
    os.makedirs(index_dir, exist_ok=True)
    line = json.dumps({
        "app_id": int(app_id),
        "name": record["title"],
        "description": record["body"],
        "release_date": release_date,
    }, ensure_ascii=False)
    #Append mode adds one line at the end and never touches the earlier lines.
    with open(os.path.join(index_dir, ADDED_FILE), "a", encoding="utf-8") as f:
        f.write(line + "\n")

#Reading the log back as a list of dicts. Returns an empty list if there is no log yet.
#A game that appears twice keeps only its first line.
def load_added_games(index_dir):
    path = os.path.join(index_dir, ADDED_FILE)
    if not os.path.exists(path):
        return []
    games = []
    seen = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            #A crash in the middle of a write can leave a broken last line, so a line that is not valid JSON is skipped.
            try:
                game = json.loads(line)
            except json.JSONDecodeError:
                continue
            if game["app_id"] in seen:
                continue
            seen.add(game["app_id"])
            games.append(game)
    return games

#After a rebuild, the metadata files come from the CSV and do not know the added games.
#This puts their metadata and descriptions back, using the same defaults as add_document (review count 0, ratio 0.815, is_custom True).
def restore_added_metadata(index_dir):
    metadata = load_metadata(index_dir)
    offsets = load_description_offsets(index_dir)
    for game in load_added_games(index_dir):
        app_id = game["app_id"]
        #A game that is already in the metadata (for example the CSV now contains it) is left alone.
        if app_id in metadata:
            continue
        record, raw_description = record_from_values(
            app_id=app_id,
            name=game["name"],
            description=game["description"],
            release_date=game["release_date"],
            review_count=0,
            positive_ratio=0.815,
            is_custom=True,
        )
        append_description(index_dir, app_id, raw_description, offsets)
        metadata[app_id] = record
    save_metadata(metadata, os.path.join(index_dir, METADATA_FILE))