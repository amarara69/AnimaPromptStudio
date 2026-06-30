from collections import Counter


SORT_DEFINITIONS = {
    "artist": [
        {"id": "works-desc", "label": "Work Count"},
        {"id": "unique-desc", "label": "Score"},
        {"id": "name-asc", "label": "A-Z"},
        {"id": "favorite-desc", "label": "Favorites"},
        {"id": "random", "label": "Random"},
    ],
    "character": [
        {"id": "works-desc", "label": "Work Count"},
        {"id": "name-asc", "label": "Name A-Z"},
        {"id": "favorite-desc", "label": "Favorites"},
        {"id": "random", "label": "Random"},
    ],
    "clothing": [
        {"id": "id-desc", "label": "Latest"},
        {"id": "id-asc", "label": "Oldest"},
        {"id": "name-asc", "label": "Name A-Z"},
        {"id": "favorite-desc", "label": "Favorites"},
        {"id": "random", "label": "Random"},
    ],
    "scene": [
        {"id": "id-desc", "label": "Latest"},
        {"id": "id-asc", "label": "Oldest"},
        {"id": "name-asc", "label": "Name A-Z"},
        {"id": "favorite-desc", "label": "Favorites"},
        {"id": "random", "label": "Random"},
    ],
    "action": [
        {"id": "id-desc", "label": "Latest"},
        {"id": "id-asc", "label": "Oldest"},
        {"id": "name-asc", "label": "Name A-Z"},
        {"id": "favorite-desc", "label": "Favorites"},
        {"id": "random", "label": "Random"},
    ],
}

FACET_DEFINITIONS = {
    "character": [
        {"id": "gender", "label": "Gender", "searchable": False, "limit": 30},
        {"id": "hair", "label": "Hair", "searchable": False, "limit": 60},
        {"id": "eye", "label": "Eyes", "searchable": False, "limit": 60},
        {"id": "series", "label": "Series", "searchable": False, "limit": 60},
    ],
    "clothing": [
        {"id": "category", "label": "Category", "searchable": False, "limit": 60},
        {"id": "trait", "label": "Trait", "searchable": False, "limit": 80},
    ],
    "scene": [
        {"id": "category", "label": "Category", "searchable": False, "limit": 60},
        {"id": "trait", "label": "Trait", "searchable": False, "limit": 80},
    ],
    "action": [
        {"id": "category", "label": "Category", "searchable": False, "limit": 60},
        {"id": "trait", "label": "Trait", "searchable": False, "limit": 80},
    ],
}

VALUE_LABELS = {
    "gender": {
        "1girl": "Female",
        "1boy": "Male",
        "no humans": "Non-Human",
        "1other": "Ambiguous",
    },
}


def facet_definitions(group):
    return [dict(item) for item in FACET_DEFINITIONS.get(group, [])]


def sort_options(group):
    return [dict(item) for item in SORT_DEFINITIONS.get(group, [])]


def default_sort(group):
    options = sort_options(group)
    return options[0]["id"] if options else ""


def is_sortable_group(group):
    return bool(sort_options(group))


def parse_filter_params(values):
    filters = {}
    for value in values or []:
        if ":" not in value:
            continue
        facet, raw = value.split(":", 1)
        facet = facet.strip()
        raw = raw.strip()
        if facet and raw:
            filters.setdefault(facet, set()).add(raw)
    return filters


def tag_filter_values(tag, facet):
    values = tag.get("filter_values") or {}
    raw_values = values.get(facet, [])
    if isinstance(raw_values, str):
        raw_values = [raw_values]
    return [str(value) for value in raw_values if value]


def label_for_value(facet, value):
    value = str(value)
    if value in VALUE_LABELS.get(facet, {}):
        return VALUE_LABELS[facet][value]
    return value.replace("_", " ").title()


def facet_payload(items, group, facet=None, query=""):
    definitions = facet_definitions(group)
    if facet:
        definitions = [item for item in definitions if item["id"] == facet]
    query = (query or "").strip().lower()
    payload = []

    for definition in definitions:
        facet_id = definition["id"]
        counts = Counter()
        for tag in items:
            for value in tag_filter_values(tag, facet_id):
                label = label_for_value(facet_id, value)
                if query and query not in value.lower() and query not in label.lower():
                    continue
                counts[value] += 1

        values = [
            {
                "value": value,
                "label": label_for_value(facet_id, value),
                "count": count,
            }
            for value, count in counts.items()
        ]
        values.sort(key=lambda item: (-item["count"], item["label"].lower()))
        limit = int(definition.get("limit") or 40)
        payload.append({
            **definition,
            "total": len(values),
            "values": values[:limit],
        })

    return payload
