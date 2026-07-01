import json
import random
import hashlib
from collections import Counter

from .anima_tools_catalog import GROUP_LABELS, GROUPS, SOURCE_FILES, adapt_split_sources
from .catalog_filters import (
    default_sort,
    facet_payload,
    is_sortable_group,
    parse_filter_params,
    sort_options,
    tag_filter_values,
)
from .config import project_path


class TagRepository:
    def __init__(self, config, log):
        self.config = config
        self.log = log
        self.sources = {}
        self.tags = []
        self.image_urls = set()
        self.reload()

    def reload(self):
        data_dir = project_path(self.config["data"].get("tag_dir", "data/anima_tools"))
        if not data_dir.exists():
            self.sources = {}
            self.tags = []
            self.image_urls = set()
            self.log.info("Anima-Tools data directory not found. Run scripts/import_anima_tools.py.", path=str(data_dir))
            return

        sources = {}
        for source_type, file_name in SOURCE_FILES.items():
            path = data_dir / file_name
            if not path.exists():
                sources[source_type] = {} if source_type == "character_official" else []
                continue
            with path.open("r", encoding="utf-8") as handle:
                sources[source_type] = json.load(handle)

        self.sources = sources
        self.tags = adapt_split_sources(sources)
        self.image_urls = {tag.get("image") for tag in self.tags if tag.get("image")}
        self.log.info("Loaded Anima-Tools catalog.", count=len(self.tags), path=str(data_dir))

    def catalog(self):
        counts = Counter(tag.get("type", "other") for tag in self.tags)
        counts["all"] = len(self.tags)
        return {
            "groups": [
                {"id": group, "label": GROUP_LABELS.get(group, group.title()), "count": counts.get(group, 0)}
                for group in GROUPS
            ],
            "sorts": {group: sort_options(group) for group in GROUPS},
            "defaults": {group: default_sort(group) for group in GROUPS},
            "total": len(self.tags),
        }

    def facets(self, group="all", facet=None, q=""):
        group = (group or "all").lower()
        items = self._group_items(group)
        return {"facets": facet_payload(items, group, facet=facet, query=q)}

    def query(self, group="all", q="", page=1, page_size=30, source="all", image="all", sort=None, filters=None, seed=None, liked_ids=None):
        page = max(int(page or 1), 1)
        page_size = min(max(int(page_size or 30), 1), 200)
        q = (q or "").strip().lower()
        group = (group or "all").lower()
        sort = (sort or default_sort(group)).lower()
        parsed_filters = parse_filter_params(filters)
        liked_ids = set(liked_ids or [])

        items = self._group_items(group)
        if parsed_filters:
            items = [tag for tag in items if self._matches_filters(tag, parsed_filters, group)]
        if q:
            items = [tag for tag in items if self._matches(tag, q)]
        items = self._sort(items, sort, group=group, seed=seed, liked_ids=liked_ids)

        start = (page - 1) * page_size
        end = start + page_size
        return {
            "items": items[start:end],
            "page": page,
            "page_size": page_size,
            "total": len(items),
            "has_more": end < len(items),
            "sort": sort,
        }

    def by_ids(self, ids):
        lookup = {tag.get("id"): tag for tag in self.tags}
        return [lookup[tag_id] for tag_id in ids if tag_id in lookup]

    def has_image_url(self, url):
        url = str(url or "").strip()
        if not url:
            return False
        return url in self.image_urls

    def random_tags(self, counts, fixed_tags=None, filters_by_group=None, queries_by_group=None):
        fixed_tags = fixed_tags or []
        filters_by_group = filters_by_group or {}
        queries_by_group = queries_by_group or {}
        selected = list(fixed_tags)
        selected_ids = {tag.get("id") for tag in selected}

        for group, count in counts.items():
            count = int(count or 0)
            if count <= 0:
                continue
            group_filters = parse_filter_params(filters_by_group.get(group, []))
            group_query = str(queries_by_group.get(group, "") or "").strip().lower()
            pool = [
                tag for tag in self.tags
                if tag.get("type") == group and tag.get("id") not in selected_ids
            ]
            if group_filters:
                pool = [tag for tag in pool if self._matches_filters(tag, group_filters, group)]
            if group_query:
                pool = [tag for tag in pool if self._matches(tag, group_query)]
            random.shuffle(pool)
            for tag in pool[:count]:
                selected.append(tag)
                selected_ids.add(tag.get("id"))
        return selected

    @staticmethod
    def _matches(tag, q):
        haystack = [
            tag.get("name", ""),
            tag.get("raw", ""),
            tag.get("source_group", ""),
            tag.get("source", ""),
            tag.get("source_id", ""),
            tag.get("original_id", ""),
            tag.get("copyright", ""),
            tag.get("gender", ""),
            tag.get("hair", ""),
            tag.get("eye", ""),
            " ".join(tag.get("aliases", [])),
            " ".join(tag.get("keywords", [])),
            " ".join(tag.get("categories", [])),
            " ".join(tag.get("traits", [])),
        ]
        return q in " ".join(str(part) for part in haystack).lower()

    @staticmethod
    def _matches_filters(tag, filters, group):
        for facet, selected in filters.items():
            values = set(tag_filter_values(tag, facet))
            if facet == "trait" and group in {"clothing", "scene", "action"}:
                if not set(selected).issubset(values):
                    return False
            elif not values.intersection(selected):
                return False
        return True

    def _group_items(self, group):
        if group == "all":
            return list(self.tags)
        return [tag for tag in self.tags if tag.get("type") == group]

    @staticmethod
    def _sort(items, sort, group="all", seed=None, liked_ids=None):
        if not is_sortable_group(group):
            return list(items)
        liked_ids = set(liked_ids or [])

        def name_key(tag):
            return str(tag.get("name") or "").lower()

        def source_id_key(tag):
            return str(tag.get("source_id") or tag.get("id") or "")

        def works(tag):
            return int(tag.get("post_count") or 0)

        def uniqueness(tag):
            return float(tag.get("uniqueness_score") or 0)

        def favorite_key(tag):
            return 0 if tag.get("id") in liked_ids else 1

        if sort == "random":
            seed_value = str(seed or "default")
            return sorted(items, key=lambda tag: hashlib.sha1(f"{seed_value}:{tag.get('id')}".encode("utf-8")).hexdigest())

        if group == "artist":
            if sort == "unique-desc":
                return sorted(items, key=lambda tag: (-uniqueness(tag), name_key(tag)))
            if sort == "name-asc":
                return sorted(items, key=lambda tag: name_key(tag))
            if sort == "favorite-desc":
                return sorted(items, key=lambda tag: (favorite_key(tag), -works(tag), name_key(tag)))
            return sorted(items, key=lambda tag: (-works(tag), name_key(tag)))

        if group == "character":
            if sort == "favorite-desc":
                return sorted(items, key=lambda tag: (favorite_key(tag), -works(tag), name_key(tag)))
            if sort == "name-asc":
                return sorted(items, key=lambda tag: name_key(tag))
            return sorted(items, key=lambda tag: (-works(tag), name_key(tag)))

        if group in {"clothing", "scene", "action"}:
            if sort == "favorite-desc":
                return sorted(items, key=lambda tag: (favorite_key(tag), name_key(tag)))
            if sort == "id-desc":
                return sorted(items, key=lambda tag: source_id_key(tag), reverse=True)
            if sort == "name-asc":
                return sorted(items, key=lambda tag: name_key(tag))
            return sorted(items, key=lambda tag: source_id_key(tag))

        return list(items)
