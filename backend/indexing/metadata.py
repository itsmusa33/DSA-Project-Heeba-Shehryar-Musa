#This is the metadata file.
#It stores compact game details (name, short description, image URL, genres and the five ranking fields)
#keyed by app_id in metadata.json, while keeping long descriptions on disk in descriptions.dat + descriptions.idx
#so all 50,000 games fit comfortably within the memory limit.

from __future__ import annotations

import gc
import json
import math
import os
import re
from datetime import datetime
from typing import Any

import pandas as pd

#Output filenames saved inside the index folder.
METADATA_FILE = "metadata.json"
DESCRIPTIONS_DATA_FILE = "descriptions.dat"
DESCRIPTIONS_INDEX_FILE = "descriptions.idx"

#Cap short_description length so metadata.json stays small across 50,000 games.
SHORT_DESC_LIMIT = 260
TAG_RE = re.compile(r"<[^>]+>")

#Only read the columns needed for display and ranking when scanning CSV files.
METADATA_COLUMNS = {
    "app_id",
    "name",
    "short_description",
    "description",
    "header_image",
    "release_date",
    "positive",
    "negative",
    "review_count",
    "positive_ratio",
    "recommendations",
    "peak_ccu",
    "genres",
    "categories",
    "developers",
    "publishers",
}


#Converts missing or NaN cell values into an empty string.
def clean_str(value: Any) -> str:
    #Pandas stores empty cells as float NaN, so checking math.isnan prevents "nan" strings.
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


#Splits semicolon- or comma-separated metadata strings (such as genres) into a clean list.
def split_list(value: Any) -> list[str]:
    #JSON uploads already pass a Python list or tuple, so just strip each item.
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return []
    text = str(value).strip()
    if not text:
        return []
    #FronkonGames CSV uses ";" while some JSON records use ",", so pick whichever separator appears.
    sep = ";" if ";" in text else ","
    return [part.strip() for part in text.split(sep) if part.strip()]


#Normalizes Steam release dates (e.g. "Oct 21, 2008") into YYYY-MM-DD for sorting and recency decay.
def to_iso_date(value: Any) -> str:
    raw = clean_str(value)
    if not raw:
        return ""
    #Already in ISO format (e.g. "2023-08-14").
    if re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        return raw[:10]
    #Try the common Steam date formats before returning the raw text as fallback.
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%d %b, %Y", "%b %Y", "%Y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw


#Safely converts numeric fields to int, returning 0 for missing or invalid cells.
def safe_int(value: Any) -> int:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return 0
    try:
        #Parse via float first so values like "120.0" convert cleanly to int.
        return int(float(value))
    except (ValueError, TypeError):
        return 0


#Normalizes positive_ratio to [0.0, 1.0], computing it from positive/negative votes if absent.
def safe_ratio(value: Any, positive: int, negative: int) -> float:
    if value is not None and not (isinstance(value, float) and math.isnan(value)):
        try:
            r = float(value)
            #Some datasets store percentages like 89.2 instead of 0.892, so scale down to 0..1.
            if r > 1.0:
                r = r / 100.0
            return max(0.0, min(1.0, r))
        except (ValueError, TypeError):
            pass
    #If positive_ratio is missing, calculate it from raw positive and negative vote counts.
    total = positive + negative
    return (positive / total) if total > 0 else 0.0


#Builds one clean metadata dictionary plus the raw full description text.
def record_from_values(
    app_id: int,
    name: Any = "",
    short_description: Any = "",
    description: Any = "",
    header_image: Any = "",
    release_date: Any = "",
    positive: Any = 0,
    negative: Any = 0,
    review_count: Any = 0,
    positive_ratio: Any = None,
    recommendations: Any = 0,
    peak_ccu: Any = 0,
    genres: Any = (),
    categories: Any = (),
    developers: Any = (),
    publishers: Any = (),
    is_custom: bool = False,
) -> tuple[dict[str, Any], str]:
    raw_desc = clean_str(description)
    short_desc = clean_str(short_description)
    #Fall back to an HTML-stripped excerpt when short_description is missing in the dataset.
    if not short_desc and raw_desc:
        short_desc = re.sub(r"\s+", " ", TAG_RE.sub(" ", raw_desc)).strip()[:SHORT_DESC_LIMIT]
    elif len(short_desc) > SHORT_DESC_LIMIT:
        short_desc = short_desc[:SHORT_DESC_LIMIT]

    pos = safe_int(positive)
    neg = safe_int(negative)
    #Use explicit review_count if present, otherwise sum positive + negative votes.
    rev = safe_int(review_count) or (pos + neg)
    ratio = round(safe_ratio(positive_ratio, pos, neg), 4)

    #Full description is returned separately so it stays on disk instead of bloating RAM.
    record = {
        "app_id": int(app_id),
        "name": clean_str(name),
        "short_description": short_desc,
        "header_image": clean_str(header_image),
        "release_date": to_iso_date(release_date),
        "positive_ratio": ratio,
        "review_count": rev,
        "recommendations": safe_int(recommendations),
        "peak_ccu": safe_int(peak_ccu),
        "genres": split_list(genres),
        "categories": split_list(categories),
        "developers": split_list(developers),
        "publishers": split_list(publishers),
        "is_custom": bool(is_custom),
    }
    return record, raw_desc


#Writes metadata.json atomically via a temporary file so concurrent readers never see a half-written file.
def save_metadata(metadata: dict[int, dict[str, Any]], path: str) -> None:
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f)
    #os.replace swaps the completed temp file into place in one atomic step.
    os.replace(tmp_path, path)


#Loads metadata.json and converts string JSON keys back to integer app_ids.
def load_metadata(index_folder: str) -> dict[int, dict[str, Any]]:
    path = os.path.join(index_folder, METADATA_FILE)
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    #JSON converts integer dictionary keys to strings, so cast them back to int.
    return {int(app_id): info for app_id, info in raw.items()}


#Loads app_id -> (byte_offset, byte_length) from descriptions.idx for O(1) disk seeks.
def load_description_offsets(index_folder: str) -> dict[int, tuple[int, int]]:
    idx_path = os.path.join(index_folder, DESCRIPTIONS_INDEX_FILE)
    if not os.path.exists(idx_path):
        return {}
    offsets: dict[int, tuple[int, int]] = {}
    with open(idx_path, "r", encoding="utf-8") as f:
        for line in f:
            #Each line stores: app_id <tab> byte_offset <tab> byte_length.
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3:
                offsets[int(parts[0])] = (int(parts[1]), int(parts[2]))
    return offsets


#Reads one game's full description directly from descriptions.dat using its stored byte offset.
def read_description(index_folder: str, app_id: int, offsets: dict[int, tuple[int, int]]) -> str:
    loc = offsets.get(app_id)
    if loc is None:
        return ""
    offset, length = loc
    if length <= 0:
        return ""
    dat_path = os.path.join(index_folder, DESCRIPTIONS_DATA_FILE)
    if not os.path.exists(dat_path):
        return ""
    try:
        #Open in binary mode so byte offsets match UTF-8 multi-byte characters accurately.
        with open(dat_path, "rb") as f:
            f.seek(offset)
            return f.read(length).decode("utf-8", errors="replace")
    except OSError:
        return ""


#Appends a new description to descriptions.dat and records its offset in descriptions.idx.
def append_description(
    index_folder: str,
    app_id: int,
    description: str,
    offsets: dict[int, tuple[int, int]],
) -> None:
    if not description:
        return
    os.makedirs(index_folder, exist_ok=True)
    dat_path = os.path.join(index_folder, DESCRIPTIONS_DATA_FILE)
    idx_path = os.path.join(index_folder, DESCRIPTIONS_INDEX_FILE)
    encoded = description.encode("utf-8", errors="replace")
    #Seek to end and record f.tell() as the starting byte offset of the new description.
    with open(dat_path, "ab") as df:
        offset = df.tell()
        df.write(encoded)
    length = len(encoded)
    with open(idx_path, "a", encoding="utf-8") as xf:
        xf.write(f"{int(app_id)}\t{offset}\t{length}\n")
    offsets[int(app_id)] = (offset, length)


#Builds metadata.json and descriptions.dat/.idx from an already-loaded DataFrame.
def build_metadata_from_df(df: pd.DataFrame, out_dir: str) -> tuple[dict[int, dict[str, Any]], dict[int, tuple[int, int]]]:
    os.makedirs(out_dir, exist_ok=True)
    dat_tmp = os.path.join(out_dir, "." + DESCRIPTIONS_DATA_FILE + ".tmp")
    idx_tmp = os.path.join(out_dir, "." + DESCRIPTIONS_INDEX_FILE + ".tmp")

    #Map column names to integer positions once so itertuples can read rows without dict allocations.
    cols = list(df.columns)
    col_pos = {c: i for i, c in enumerate(cols)}
    idx_app = col_pos["app_id"]

    metadata: dict[int, dict[str, Any]] = {}
    offsets: dict[int, tuple[int, int]] = {}
    byte_offset = 0

    with open(dat_tmp, "wb") as df_out, open(idx_tmp, "w", encoding="utf-8") as idx_out:
        for row in df.itertuples(index=False, name=None):
            raw_id = row[idx_app]
            if raw_id is None or (isinstance(raw_id, float) and math.isnan(raw_id)):
                continue
            app_id = int(float(raw_id))
            if app_id in metadata:
                continue

            #Helper to read optional columns safely if a sample CSV omits some fields.
            def _get(col: str, default: Any = "") -> Any:
                pos = col_pos.get(col)
                return row[pos] if pos is not None else default

            rec, raw_desc = record_from_values(
                app_id=app_id,
                name=_get("name"),
                short_description=_get("short_description"),
                description=_get("description"),
                header_image=_get("header_image"),
                release_date=_get("release_date"),
                positive=_get("positive", 0),
                negative=_get("negative", 0),
                review_count=_get("review_count", 0),
                positive_ratio=_get("positive_ratio", None),
                recommendations=_get("recommendations", 0),
                peak_ccu=_get("peak_ccu", 0),
                genres=_get("genres", ""),
                categories=_get("categories", ""),
                developers=_get("developers", ""),
                publishers=_get("publishers", ""),
            )
            metadata[app_id] = rec
            #Write full description bytes sequentially and save its (offset, length) in the index file.
            if raw_desc:
                encoded = raw_desc.encode("utf-8", errors="replace")
                length = len(encoded)
                df_out.write(encoded)
                idx_out.write(f"{app_id}\t{byte_offset}\t{length}\n")
                offsets[app_id] = (byte_offset, length)
                byte_offset += length

    os.replace(dat_tmp, os.path.join(out_dir, DESCRIPTIONS_DATA_FILE))
    os.replace(idx_tmp, os.path.join(out_dir, DESCRIPTIONS_INDEX_FILE))
    save_metadata(metadata, os.path.join(out_dir, METADATA_FILE))
    return metadata, offsets


#Streams a CSV / CSV.GZ file in chunks to build metadata and disk descriptions with low peak RAM.
def build_metadata_chunked(
    csv_path: str,
    out_dir: str,
    chunk_size: int = 2000,
) -> tuple[dict[int, dict[str, Any]], dict[int, tuple[int, int]]]:
    os.makedirs(out_dir, exist_ok=True)
    dat_tmp = os.path.join(out_dir, "." + DESCRIPTIONS_DATA_FILE + ".tmp")
    idx_tmp = os.path.join(out_dir, "." + DESCRIPTIONS_INDEX_FILE + ".tmp")

    metadata: dict[int, dict[str, Any]] = {}
    offsets: dict[int, tuple[int, int]] = {}
    byte_offset = 0

    #Stream the CSV in slices of chunk_size so the full 112 MB file is never loaded at once.
    reader = pd.read_csv(
        csv_path,
        chunksize=chunk_size,
        usecols=lambda c: c in METADATA_COLUMNS,
        low_memory=False,
    )
    with open(dat_tmp, "wb") as df_out, open(idx_tmp, "w", encoding="utf-8") as idx_out:
        for chunk in reader:
            cols = list(chunk.columns)
            col_pos = {c: i for i, c in enumerate(cols)}
            idx_app = col_pos["app_id"]
            for row in chunk.itertuples(index=False, name=None):
                raw_id = row[idx_app]
                if raw_id is None or (isinstance(raw_id, float) and math.isnan(raw_id)):
                    continue
                app_id = int(float(raw_id))
                if app_id in metadata:
                    continue

                def _get(col: str, default: Any = "") -> Any:
                    pos = col_pos.get(col)
                    return row[pos] if pos is not None else default

                rec, raw_desc = record_from_values(
                    app_id=app_id,
                    name=_get("name"),
                    short_description=_get("short_description"),
                    description=_get("description"),
                    header_image=_get("header_image"),
                    release_date=_get("release_date"),
                    positive=_get("positive", 0),
                    negative=_get("negative", 0),
                    review_count=_get("review_count", 0),
                    positive_ratio=_get("positive_ratio", None),
                    recommendations=_get("recommendations", 0),
                    peak_ccu=_get("peak_ccu", 0),
                    genres=_get("genres", ""),
                    categories=_get("categories", ""),
                    developers=_get("developers", ""),
                    publishers=_get("publishers", ""),
                )
                metadata[app_id] = rec
                if raw_desc:
                    encoded = raw_desc.encode("utf-8", errors="replace")
                    length = len(encoded)
                    df_out.write(encoded)
                    idx_out.write(f"{app_id}\t{byte_offset}\t{length}\n")
                    offsets[app_id] = (byte_offset, length)
                    byte_offset += length
            #Release each DataFrame slice right away so peak RAM stays small on 50k rows.
            del chunk
            gc.collect()

    os.replace(dat_tmp, os.path.join(out_dir, DESCRIPTIONS_DATA_FILE))
    os.replace(idx_tmp, os.path.join(out_dir, DESCRIPTIONS_INDEX_FILE))
    save_metadata(metadata, os.path.join(out_dir, METADATA_FILE))
    return metadata, offsets
