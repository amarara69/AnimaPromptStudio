import hashlib
import re
from urllib.parse import quote


SOURCE_GROUPS = ["artist", "character", "clothing", "scene", "action"]
GROUPS = ["all", *SOURCE_GROUPS]

GROUP_LABELS = {
    "all": "All",
    "artist": "Artist",
    "character": "Character",
    "clothing": "Clothing",
    "scene": "Scene",
    "action": "Action",
}

SOURCE_FILES = {
    "artist": "artist.json",
    "character": "character.json",
    "character_official": "character_official.json",
    "clothing": "clothing.json",
    "scene": "scene.json",
    "action": "action.json",
}

SOURCE_REPO_NAME = "Comfyui-Anima-Tools"
ARTIST_ASSET_BASE = "https://fastly.jsdelivr.net/gh/ThetaCursed/Anima-Assets@main/images"
CHARACTER_THUMB_BASE = "https://blobs.animadex.net/Outputs/thumbs"


def adapt_split_sources(sources):
    official = sources.get("character_official") or {}
    tags = []
    for group in SOURCE_GROUPS:
        rows = sources.get(group) or []
        for row in rows:
            if not isinstance(row, dict):
                continue
            tag = adapt_row(group, row, official)
            if tag:
                tags.append(tag)
    return tags


def adapt_row(group, row, official=None):
    official = official or {}
    if group == "artist":
        return adapt_artist(row)
    if group == "character":
        return adapt_character(row, official)
    if group in {"clothing", "scene", "action"}:
        return adapt_prompt_item(group, row)
    return None


def adapt_artist(row):
    name = clean_text(row.get("name"))
    if not name:
        return None
    source_id = clean_text(row.get("id")) or stable_hash(name)[:16]
    partition = clean_text(row.get("p")) or "1"
    raw = f"@{clean_artist_name(name)}"
    return {
        "id": tag_id("artist", source_id, name),
        "type": "artist",
        "name": name,
        "raw": raw,
        "aliases": [],
        "keywords": ["artist"],
        "tooltip_tags": [raw],
        "image": f"{ARTIST_ASSET_BASE}/{partition}/{source_id}.webp",
        "source": SOURCE_REPO_NAME,
        "source_group": "artist",
        "source_file": "js/data.js",
        "source_id": source_id,
        "post_count": int_value(row.get("post_count")),
        "uniqueness_score": float_value(row.get("uniqueness_score")),
        "filter_values": {},
    }


def adapt_character(row, official):
    name = clean_text(row.get("name"))
    if not name:
        return None
    copyright_name = clean_text(row.get("copyright"))
    official_data = official.get(character_key(name, copyright_name), {}) if isinstance(official, dict) else {}
    raw = clean_text(official_data.get("trigger"))
    if not raw:
        raw = f"{name}, {copyright_name}" if copyright_name else name
    official_tags = clean_list(official_data.get("tags"))
    fallback_tags = clean_list([row.get("gender"), f"{row.get('hair')} hair" if row.get("hair") else "", f"{row.get('eye')} eyes" if row.get("eye") else ""])
    tooltip_tags = clean_list([raw, official_tags or fallback_tags])
    source_id = character_key(name, copyright_name)
    aliases = clean_list([copyright_name, row.get("gender"), row.get("hair"), row.get("eye"), official_tags])
    return {
        "id": tag_id("character", source_id, name),
        "type": "character",
        "name": name,
        "raw": raw,
        "aliases": aliases[:32],
        "keywords": clean_list([official_tags, "character", copyright_name]),
        "tooltip_tags": tooltip_tags[:48],
        "image": character_thumb_url(name, copyright_name),
        "source": SOURCE_REPO_NAME,
        "source_group": "character",
        "source_file": "js/character_data.js",
        "source_id": source_id,
        "copyright": copyright_name,
        "post_count": int_value(row.get("post_count")),
        "gender": clean_text(row.get("gender")),
        "hair": clean_text(row.get("hair")),
        "eye": clean_text(row.get("eye")),
        "filter_values": {
            "gender": clean_list([row.get("gender")]),
            "hair": clean_list([row.get("hair")]),
            "eye": clean_list([row.get("eye")]),
            "series": clean_list([copyright_name]),
        },
    }


def adapt_prompt_item(group, row):
    name = clean_text(row.get("name")) or clean_text(row.get("name_zh")) or clean_text(row.get("id"))
    raw = prompt_tags(row.get("tags") or row.get("name"))
    if not name or not raw:
        return None
    source_id = clean_text(row.get("id") or row.get("original_id")) or stable_hash(f"{group}:{raw}")[:16]
    categories = clean_list(row.get("categories"))
    traits = clean_list(row.get("traits"))
    tooltip_tags = clean_list(row.get("tags") or raw)
    return {
        "id": tag_id(group, source_id, name),
        "type": group,
        "name": name,
        "raw": raw,
        "aliases": clean_list([row.get("name_zh"), row.get("tags_zh")])[:16],
        "keywords": clean_list([categories, traits, group])[:48],
        "tooltip_tags": tooltip_tags[:80],
        "image": clean_text(row.get("preview")),
        "source": SOURCE_REPO_NAME,
        "source_group": group,
        "source_file": source_file_for_group(group),
        "source_id": source_id,
        "original_id": clean_text(row.get("original_id")),
        "categories": categories,
        "traits": traits,
        "filter_values": {
            "category": categories,
            "trait": traits,
        },
    }


def source_file_for_group(group):
    return {
        "clothing": "js/clothing_data.js",
        "scene": "js/background_data.js",
        "action": "js/pose_data.js",
    }.get(group, "")


def character_key(name, copyright_name):
    return f"{normalize_prompt_token(name)}||{normalize_prompt_token(copyright_name)}"


def character_thumb_url(name, copyright_name):
    raw_name = f"{name}, {copyright_name}" if copyright_name else name
    return f"{CHARACTER_THUMB_BASE}/{quote(raw_name, safe='')}.webp"


def prompt_tags(value):
    return ", ".join(clean_list(value))


def clean_list(values):
    cleaned = []
    if values is None:
        return cleaned
    if isinstance(values, (list, tuple, set)):
        iterable = values
    else:
        iterable = [values]
    for value in iterable:
        if value is None:
            continue
        if isinstance(value, (list, tuple, set)):
            cleaned.extend(clean_list(value))
            continue
        for piece in str(value).split(","):
            text = piece.strip()
            if text and text not in cleaned:
                cleaned.append(text)
    return cleaned


def clean_artist_name(value):
    return str(value or "").replace("\\(", "(").replace("\\)", ")").strip()


def clean_text(value):
    return str(value).strip() if value is not None else ""


def normalize_prompt_token(value):
    return str(value or "").replace("_raw_:", "").strip().lower()


def int_value(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def float_value(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def tag_id(group, source_id, name):
    return f"{group}-{slugify(source_id)}-{stable_hash(name)[:8]}"[:140]


def slugify(value):
    value = re.sub(r"[^a-zA-Z0-9]+", "-", str(value).lower()).strip("-")
    return value or "item"


def stable_hash(value):
    if isinstance(value, bytes):
        data = value
    else:
        data = str(value).encode("utf-8")
    return hashlib.sha1(data).hexdigest()
