import json

from flask import Flask, jsonify, request, send_from_directory, Response, stream_with_context
import requests

from .comfyui import ComfyUIClient
from .config import workflow_option_by_id, workflow_option_payload, workflow_option_payloads
from .generated_assets import GeneratedAssetStore
from .image_cache import ImageCache
from .llm import LLMClient
from .prompting import build_raw_prompt, tag_values
from .run_log import RunLog
from .tags import TagRepository
from .workflow import WorkflowService, normalize_cfg, normalize_steps


def create_app(config):
    app = Flask(__name__, static_folder="../static", static_url_path="/static")
    log = RunLog()
    tags = TagRepository(config, log)
    workflow_service = WorkflowService(config, log)
    comfyui = ComfyUIClient(config, log)
    generated_assets = GeneratedAssetStore(config, log)
    image_cache = ImageCache(config, log)
    llm = LLMClient(config, log)

    def build_random_result(payload, counts, fixed_tags, random_filters, random_queries, image_size, sampling, workflow_id, index):
        selected = tags.random_tags(
            counts,
            fixed_tags=fixed_tags,
            filters_by_group=random_filters,
            queries_by_group=random_queries,
        )
        prompt_payload = {
            "tags": selected,
            "extra_direction": payload.get("extra_direction", ""),
            "use_llm": payload.get("use_llm", False),
            "raw_prefix": payload.get("raw_prefix", config["raw_prompt"]["default_prefix"]),
            "submit_to_comfyui": payload.get("submit_to_comfyui", False),
        }
        if prompt_payload["use_llm"]:
            final_prompt = llm.generate(selected, prompt_payload["extra_direction"])
            mode = "llm"
        else:
            final_prompt = build_raw_prompt(
                prompt_payload["raw_prefix"],
                selected,
                prompt_payload["extra_direction"],
            )
            mode = "raw"
        workflow, workflow_path, workflow_meta = workflow_service.write_prompt(
            final_prompt,
            image_size=image_size,
            sampling=sampling,
            workflow_id=workflow_id,
        )
        comfy_payload = {"submitted": False, "prompt_id": None, "images": []}
        if prompt_payload["submit_to_comfyui"]:
            comfy_payload = comfyui.generate(workflow)
        saved_payload = generated_assets.save_run(
            final_prompt=final_prompt,
            mode=mode,
            selected_tags=tag_values(selected),
            tags=selected,
            workflow_path=workflow_path,
            workflow=workflow_meta,
            comfy_payload=comfy_payload,
            image_size=image_size,
            sampling=sampling,
            label=f"random-{index + 1:02d}",
        )
        return {
            "ok": True,
            "index": index + 1,
            "mode": mode,
            "selected_tags": tag_values(selected),
            "tags": selected,
            "final_prompt": final_prompt,
            "workflow_path": workflow_path,
            "workflow": workflow_meta,
            "image_size": image_size,
            "sampling": sampling,
            "comfyui": comfy_payload,
            "saved": saved_payload,
        }

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/catalog")
    def catalog():
        payload = tags.catalog()
        payload["default_prefix"] = config["raw_prompt"]["default_prefix"]
        default_workflow = workflow_option_by_id(config)
        payload["workflow"] = workflow_option_payload(default_workflow)
        payload["workflows"] = workflow_option_payloads(config)
        payload["image_size"] = default_image_size(config, default_workflow.get("id"))
        payload["sampling"] = default_sampling(config, default_workflow.get("id"))
        payload["comfyui"] = comfyui.status()
        return jsonify(payload)

    @app.post("/api/reload-data")
    def reload_data():
        tags.reload()
        return jsonify({"ok": True, **tags.catalog()})

    @app.get("/api/tags")
    def query_tags():
        payload = tags.query(
            group=request.args.get("group", "all"),
            q=request.args.get("q", ""),
            page=request.args.get("page", 1),
            page_size=request.args.get("page_size", 30),
            source=request.args.get("source", "all"),
            image=request.args.get("image", "all"),
            sort=request.args.get("sort"),
            filters=request.args.getlist("filter"),
            seed=request.args.get("seed"),
            liked_ids=request.args.getlist("liked"),
        )
        payload["items"] = [image_cache.tag_payload(tag) for tag in payload.get("items", [])]
        return jsonify(payload)

    @app.get("/api/facets")
    def query_facets():
        return jsonify(tags.facets(
            group=request.args.get("group", "all"),
        ))

    @app.get("/api/facet")
    def query_facet():
        return jsonify(tags.facets(
            group=request.args.get("group", "all"),
            facet=request.args.get("facet"),
            q=request.args.get("q", ""),
        ))

    @app.post("/api/prepare-prompt")
    def prepare_prompt():
        payload = request.get_json(force=True)
        try:
            selected_tags = payload.get("tags", [])
            extra_direction = payload.get("extra_direction", "")
            if payload.get("use_llm", False):
                final_prompt = llm.generate(selected_tags, extra_direction)
                mode = "llm"
            else:
                final_prompt = payload.get("final_prompt") or build_raw_prompt(
                    payload.get("raw_prefix", config["raw_prompt"]["default_prefix"]),
                    selected_tags,
                    extra_direction,
                )
                mode = "raw"
            return jsonify({
                "ok": True,
                "mode": mode,
                "selected_tags": tag_values(selected_tags),
                "final_prompt": final_prompt,
            })
        except Exception as exc:
            log.error("Prompt preparation failed.", exc=exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.post("/api/generate")
    def generate():
        payload = request.get_json(force=True)
        try:
            selected_tags = payload.get("tags", [])
            extra_direction = payload.get("extra_direction", "")
            use_llm = bool(payload.get("use_llm", False))
            workflow_config = workflow_config_from_payload(payload, config)
            workflow_id = workflow_config.get("id")
            image_size = image_size_from_payload(payload, config, workflow_id)
            sampling = sampling_from_payload(payload, config, workflow_id)
            if payload.get("prompt_prepared") and payload.get("final_prompt"):
                final_prompt = payload.get("final_prompt")
                mode = payload.get("prompt_mode") or ("llm" if use_llm else "raw")
            elif use_llm:
                final_prompt = llm.generate(selected_tags, extra_direction)
                mode = "llm"
            else:
                final_prompt = payload.get("final_prompt") or build_raw_prompt(
                    payload.get("raw_prefix", config["raw_prompt"]["default_prefix"]),
                    selected_tags,
                    extra_direction,
                )
                mode = "raw"

            workflow, workflow_path, workflow_meta = workflow_service.write_prompt(
                final_prompt,
                image_size=image_size,
                sampling=sampling,
                workflow_id=workflow_id,
            )
            comfy_payload = {"submitted": False, "prompt_id": None, "images": []}
            if payload.get("submit_to_comfyui", False):
                comfy_payload = comfyui.generate(workflow)
            saved_payload = generated_assets.save_run(
                final_prompt=final_prompt,
                mode=mode,
                selected_tags=tag_values(selected_tags),
                tags=selected_tags,
                workflow_path=workflow_path,
                workflow=workflow_meta,
                comfy_payload=comfy_payload,
                image_size=image_size,
                sampling=sampling,
                label="selected",
            )

            return jsonify({
                "ok": True,
                "mode": mode,
                "selected_tags": tag_values(selected_tags),
                "final_prompt": final_prompt,
                "workflow_path": workflow_path,
                "workflow": workflow_meta,
                "image_size": image_size,
                "sampling": sampling,
                "comfyui": comfy_payload,
                "saved": saved_payload,
            })
        except Exception as exc:
            log.error("Generation failed.", exc=exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.post("/api/random-batch")
    def random_batch():
        payload = request.get_json(force=True)
        try:
            count = max(int(payload.get("count", 1)), 1)
            counts = {
                "artist": payload.get("artist_count", 0),
                "character": payload.get("character_count", 0),
                "clothing": payload.get("clothing_count", 0),
                "scene": payload.get("scene_count", 0),
                "action": payload.get("action_count", 0),
                "style": payload.get("style_count", 0),
                "lighting": payload.get("lighting_count", 0),
                "composition": payload.get("composition_count", 0),
            }
            fixed_tags = payload.get("fixed_tags", [])
            random_filters = payload.get("random_filters") or {}
            random_queries = payload.get("random_queries") or {}
            workflow_config = workflow_config_from_payload(payload, config)
            workflow_id = workflow_config.get("id")
            image_size = image_size_from_payload(payload, config, workflow_id)
            sampling = sampling_from_payload(payload, config, workflow_id)
            results = []
            for index in range(count):
                results.append(build_random_result(
                    payload,
                    counts,
                    fixed_tags,
                    random_filters,
                    random_queries,
                    image_size,
                    sampling,
                    workflow_id,
                    index,
                ))
            return jsonify({"ok": True, "results": results})
        except Exception as exc:
            log.error("Random batch failed.", exc=exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.post("/api/random-batch-stream")
    def random_batch_stream():
        payload = request.get_json(force=True)
        count = max(int(payload.get("count", 1)), 1)
        counts = {
            "artist": payload.get("artist_count", 0),
            "character": payload.get("character_count", 0),
            "clothing": payload.get("clothing_count", 0),
            "scene": payload.get("scene_count", 0),
            "action": payload.get("action_count", 0),
            "style": payload.get("style_count", 0),
            "lighting": payload.get("lighting_count", 0),
            "composition": payload.get("composition_count", 0),
        }
        fixed_tags = payload.get("fixed_tags", [])
        random_filters = payload.get("random_filters") or {}
        random_queries = payload.get("random_queries") or {}
        workflow_config = workflow_config_from_payload(payload, config)
        workflow_id = workflow_config.get("id")
        image_size = image_size_from_payload(payload, config, workflow_id)
        sampling = sampling_from_payload(payload, config, workflow_id)

        @stream_with_context
        def stream_results():
            for index in range(count):
                try:
                    result = build_random_result(
                        payload,
                        counts,
                        fixed_tags,
                        random_filters,
                        random_queries,
                        image_size,
                        sampling,
                        workflow_id,
                        index,
                    )
                    yield json.dumps({"type": "result", "result": result}, ensure_ascii=False) + "\n"
                except Exception as exc:
                    log.error("Random batch item failed.", exc=exc)
                    yield json.dumps({
                        "type": "error",
                        "ok": False,
                        "index": index + 1,
                        "error": str(exc),
                    }, ensure_ascii=False) + "\n"
                    return
            yield json.dumps({"type": "done", "ok": True, "count": count}, ensure_ascii=False) + "\n"

        return Response(stream_results(), mimetype="application/x-ndjson")

    @app.get("/api/comfy-image")
    def comfy_image():
        try:
            params = {
                "filename": request.args.get("filename", ""),
                "type": request.args.get("type", "output"),
                "subfolder": request.args.get("subfolder", ""),
            }
            base_url = config["comfyui"]["base_url"].rstrip("/")
            upstream = requests.get(f"{base_url}/view", params=params, timeout=60)
            upstream.raise_for_status()
            return Response(upstream.content, content_type=upstream.headers.get("Content-Type", "image/png"))
        except Exception as exc:
            log.error("Image proxy failed.", exc=exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.get("/api/cached-image/<digest>")
    def cached_image(digest):
        url = request.args.get("url", "")
        try:
            if not tags.has_image_url(url):
                return jsonify({"ok": False, "error": "Image URL is not in the loaded tag catalog."}), 403
            return image_cache.send(digest, url)
        except Exception as exc:
            log.error("Cached image request failed.", exc=exc, url=url)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.get("/api/generated")
    def generated_runs():
        try:
            return jsonify({
                "ok": True,
                **generated_assets.list_runs(
                    limit=request.args.get("limit", 100),
                    query=request.args.get("q", ""),
                    page=request.args.get("page", 1),
                    page_size=request.args.get("page_size"),
                ),
            })
        except Exception as exc:
            log.error("Generated gallery scan failed.", exc=exc)
            return jsonify({"ok": False, "error": str(exc)}), 500

    @app.get("/generated-assets/<path:asset_path>")
    def generated_asset(asset_path):
        return send_from_directory(generated_assets.root_dir(), asset_path)

    @app.get("/api/logs")
    def logs():
        return jsonify({"items": log.list()})

    return app


def workflow_config_from_payload(payload, config):
    return workflow_option_by_id(config, payload.get("workflow_id") or payload.get("workflow"))


def default_image_size(config, workflow_id=None):
    workflow_config = workflow_option_by_id(config, workflow_id)
    defaults = workflow_config.get("defaults", {})
    return {
        "width": int(defaults.get("width", workflow_config.get("default_width") or 1024)),
        "height": int(defaults.get("height", workflow_config.get("default_height") or 1536)),
    }


def default_sampling(config, workflow_id=None):
    workflow_config = workflow_option_by_id(config, workflow_id)
    defaults = workflow_config.get("defaults", {})
    return {
        "steps": normalize_steps(defaults.get("steps", 10)),
        "cfg": normalize_cfg(defaults.get("cfg", 1)),
    }


def image_size_from_payload(payload, config, workflow_id=None):
    default_size = default_image_size(config, workflow_id)
    return {
        "width": normalize_image_dimension(payload.get("image_width"), default_size["width"], "width"),
        "height": normalize_image_dimension(payload.get("image_height"), default_size["height"], "height"),
    }


def sampling_from_payload(payload, config, workflow_id=None):
    defaults = default_sampling(config, workflow_id)
    return {
        "steps": normalize_steps(payload.get("steps", defaults["steps"])),
        "cfg": normalize_cfg(payload.get("cfg", defaults["cfg"])),
    }


def normalize_image_dimension(value, fallback, name):
    if value in (None, ""):
        return int(fallback)
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Image {name} must be a number.")
    if number < 64 or number > 4096:
        raise ValueError(f"Image {name} must be between 64 and 4096.")
    return number
