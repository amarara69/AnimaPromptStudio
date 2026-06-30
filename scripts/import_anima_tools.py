import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = "https://github.com/nregret/Comfyui-Anima-Tools.git"
DEFAULT_BRANCH = "main"
DEFAULT_DATA_DIR = "data/anima_tools"

SOURCE_FILES = {
    "artist": "js/data.js",
    "character": "js/character_data.js",
    "character_official": "js/character_official_data.json",
    "clothing": "js/clothing_data.js",
    "scene": "js/background_data.js",
    "action": "js/pose_data.js",
}

SELECTOR_FILES = {
    "artist_selector": "js/anima_artist_selector.js",
    "character_selector": "js/anima_character_selector.js",
    "clothing_selector": "js/anima_clothing_selector.js",
    "scene_selector": "js/anima_background_selector.js",
    "action_selector": "js/anima_pose_selector.js",
}


def main():
    parser = argparse.ArgumentParser(
        description="Download and split Comfyui-Anima-Tools data files without changing their row format."
    )
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--branch", default=DEFAULT_BRANCH)
    parser.add_argument("--work-dir", default=".tmp_anima_tools")
    parser.add_argument("--data-output-dir", default=DEFAULT_DATA_DIR)
    parser.add_argument("--index-output", default="data/tags.json", help="Compatibility index pointing at split files.")
    parser.add_argument("--manifest-output", default="data/source_manifest.json")
    parser.add_argument("--download-mode", choices=["raw", "git"], default="raw")
    parser.add_argument("--refresh-sources", action="store_true", help="Re-download source files before importing.")
    parser.add_argument(
        "--include-selector-files",
        action="store_true",
        help="Also cache selector JavaScript files used to audit filter/sort behavior.",
    )
    args = parser.parse_args()

    work_dir = resolve_project_path(args.work_dir)
    if args.download_mode == "git":
        ensure_repo(args.repo, args.branch, work_dir)
        source_root = work_dir
    else:
        source_root = download_raw_sources(
            repo=args.repo,
            branch=args.branch,
            work_dir=work_dir,
            refresh=args.refresh_sources,
            include_selector_files=args.include_selector_files,
        )

    data_dir = resolve_project_path(args.data_output_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    source_counts = {}
    written_files = {}
    for source_type, rel_path in SOURCE_FILES.items():
        source_path = source_root / rel_path
        if not source_path.exists():
            raise FileNotFoundError(f"Missing source file: {source_path}")
        payload = load_source_payload(source_path)
        output_path = data_dir / f"{source_type}.json"
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        source_counts[source_type] = len(payload) if hasattr(payload, "__len__") else 0
        written_files[source_type] = relative_to_project(output_path)
        print(f"[write] {source_type:<18} {source_counts[source_type]:>6} -> {written_files[source_type]}", flush=True)

    manifest = {
        "source": "Comfyui-Anima-Tools",
        "repo": args.repo,
        "branch": args.branch,
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "download_mode": args.download_mode,
        "data_format": "source-compatible split JSON files",
        "source_files": SOURCE_FILES,
        "selector_files": SELECTOR_FILES if args.include_selector_files else {},
        "output_dir": relative_to_project(data_dir),
        "output_files": written_files,
        "source_counts": source_counts,
        "total_source_rows": sum(source_counts.values()),
        "image_mode": "remote_url",
    }
    manifest_path = resolve_project_path(args.manifest_output)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[write] manifest -> {relative_to_project(manifest_path)}", flush=True)

    index_path = resolve_project_path(args.index_output)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps({
        "source": "Comfyui-Anima-Tools",
        "format": "split-index",
        "data_dir": relative_to_project(data_dir),
        "files": written_files,
        "manifest": relative_to_project(manifest_path),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[write] index -> {relative_to_project(index_path)}", flush=True)


def resolve_project_path(value):
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def relative_to_project(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def ensure_repo(repo, branch, work_dir):
    if work_dir.exists() and (work_dir / ".git").exists():
        subprocess.run(["git", "-C", str(work_dir), "fetch", "--depth", "1", "origin", branch], check=True)
        subprocess.run(["git", "-C", str(work_dir), "checkout", branch], check=True)
        subprocess.run(["git", "-C", str(work_dir), "pull", "--ff-only"], check=True)
        return
    if work_dir.exists():
        shutil.rmtree(work_dir)
    subprocess.run(["git", "clone", "--depth", "1", "--branch", branch, repo, str(work_dir)], check=True)


def download_raw_sources(repo, branch, work_dir, refresh=False, include_selector_files=False):
    if refresh and work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    rel_paths = list(SOURCE_FILES.values())
    if include_selector_files:
        rel_paths.extend(SELECTOR_FILES.values())

    for rel_path in dict.fromkeys(rel_paths):
        target = work_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not refresh:
            print(f"[source] cached     {rel_path}", flush=True)
            continue
        url = raw_github_url(repo, branch, rel_path)
        print(f"[source] downloading {rel_path}", flush=True)
        target.write_bytes(fetch_bytes(url))
    return work_dir


def raw_github_url(repo, branch, rel_path):
    repo_path = repo.removesuffix(".git").replace("https://github.com/", "")
    return f"https://raw.githubusercontent.com/{repo_path}/{branch}/{rel_path}"


def load_source_payload(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return json.loads(extract_js_array(text))


def extract_js_array(text):
    start = text.find("[")
    if start < 0:
        raise ValueError("No JavaScript array literal found.")
    depth = 0
    quote = None
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise ValueError("Unterminated JavaScript array literal.")


def fetch_bytes(url, timeout=30):
    request = Request(url, headers={"User-Agent": "Anima-Prompt-Studio"})
    last_error = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise last_error


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
