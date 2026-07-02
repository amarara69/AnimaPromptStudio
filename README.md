# Anima Prompt Studio

Anima Prompt Studio is a standalone local Web UI for building Anima / ComfyUI prompts from imported tag data. It is not a ComfyUI custom node. The left side is always a tag browser and selector. The right side shows selected tags, generation mode, final prompt, and generated images returned by ComfyUI.

## Install

```powershell
python -m pip install -r requirements.txt
```

## Import Tag Data

Tag data is not handwritten in the app. Run the importer to download source-compatible data files from `nregret/Comfyui-Anima-Tools`.

```powershell
python scripts/import_anima_tools.py
```

By default this performs a cached raw-file import from GitHub:

- The importer does not call external catalog APIs.
- The importer does not download preview images locally.
- Each Anima-Tools source category is written as its own JSON file.

The script reads public source files such as:

- `js/data.js` for artists.
- `js/character_data.js` and `js/character_official_data.json` for characters.
- `js/clothing_data.js` for clothing tags.
- `js/background_data.js` for scene tags.
- `js/pose_data.js` for action tags.

It writes:

- `data/anima_tools/artist.json`
- `data/anima_tools/character.json`
- `data/anima_tools/character_official.json`
- `data/anima_tools/clothing.json`
- `data/anima_tools/scene.json`
- `data/anima_tools/action.json`
- `data/tags.json` as a small compatibility index for the split files.
- `data/source_manifest.json`

Preview image source data keeps remote URLs. The browser does not load those remote URLs directly: `/api/tags` rewrites each image to `/api/cached-image/...`, and the backend downloads the image into `data/image_cache` on the first request. Later requests are served from the local backend cache. Artist previews follow the Anima-Tools selector asset URL rule, and clothing, scene, and action previews use the `preview` URL stored in the source data.

Useful import options:

```powershell
python scripts/import_anima_tools.py --download-mode git
python scripts/import_anima_tools.py --refresh-sources
python scripts/import_anima_tools.py --include-selector-files
```

The UI reads `data/anima_tools` through the backend. Tags without images still render with a fallback block.

## Configure LLM

Edit `config.json`. The API key is intentionally empty and must be filled by you.

```json
{
  "llm": {
    "base_url": "",
    "api_key": "",
    "model": "",
    "timeout_seconds": 60
  }
}
```

`prompt.txt` is loaded as the system prompt for LLM mode. The backend removes markdown code fences from LLM output before writing the final prompt to the workflow.

## Configure ComfyUI

Edit the ComfyUI section in `config.json`.

```json
{
  "comfyui": {
    "base_url": "http://127.0.0.1:8188",
    "client_id": "anima-ui",
    "poll_interval_seconds": 1,
    "timeout_seconds": 300
  }
}
```

When `Submit to ComfyUI` is enabled, the backend:

1. POSTs the generated workflow to `/prompt`.
2. Polls `/history/{prompt_id}`.
3. Extracts generated image metadata.
4. Proxies `/view` through `/api/comfy-image`.
5. Shows the returned images in the right-side Generated Images area.

## Configure Workflow Nodes

The default `config.json` is set for the included `workflows/Anima8.json` and can expose multiple workflow choices in the UI:

```json
{
  "workflow": {
    "default": "anima8",
    "source": "workflows/Anima8.json",
    "output": "workflows/Anima8.generated.json",
    "input_bindings": {
      "prompt": "11.inputs.text",
      "seed": "24.inputs.seed",
      "width": "12.inputs.width",
      "height": "12.inputs.height",
      "steps": "24.inputs.steps",
      "cfg": "24.inputs.cfg"
    },
    "defaults": {
      "width": 1024,
      "height": 1536,
      "steps": 10,
      "cfg": 1
    },
    "options": [
      {
        "id": "anima8",
        "label": "Anima8",
        "source": "workflows/Anima8.json",
        "output": "workflows/Anima8.generated.json",
        "input_bindings": {
          "prompt": "11.inputs.text",
          "seed": "24.inputs.seed",
          "width": "12.inputs.width",
          "height": "12.inputs.height",
          "steps": "24.inputs.steps",
          "cfg": "24.inputs.cfg"
        },
        "defaults": {
          "width": 1024,
          "height": 1536,
          "steps": 10,
          "cfg": 1
        }
      },
      {
        "id": "anima-mm",
        "label": "Anima-mm",
        "source": "workflows/Anima-mm.json",
        "output": "workflows/Anima-mm.generated.json",
        "input_bindings": {
          "prompt": "651.inputs.text",
          "seed": "639.inputs.seed",
          "width": "768.inputs.width",
          "height": "768.inputs.height",
          "steps": "639.inputs.steps",
          "cfg": "639.inputs.cfg"
        },
        "defaults": {
          "width": 1024,
          "height": 1536,
          "steps": 10,
          "cfg": 1
        }
      }
    ]
  }
}
```

Each item in `workflow.options` appears in the right-side `Workflow` selector under Advanced options. `workflow.default` is selected on page load. The top-level `workflow.source`, `workflow.output`, `workflow.input_bindings`, and `workflow.defaults` are still supported for older single-workflow configs; when `workflow.options` is omitted, the app treats those top-level fields as one workflow option.

If you replace or add a workflow, open the workflow JSON and bind each UI field to the target ComfyUI input with `node_id.inputs.input_name`. For a common ComfyUI workflow, the positive prompt is usually a `CLIPTextEncode` node whose `inputs` include `text`; sampler values such as `seed`, `steps`, and `cfg` are usually on a `KSampler` node. If a random seed should not be written, set the `seed` binding to an empty string.

Every generation reads a fresh copy from the selected workflow's `source`, writes the final prompt, image size, sampler settings, and optionally a random seed, then saves that workflow's `output`. Generated run metadata stores the selected workflow id, label, source, and output so the gallery can show which workflow was used.

## Start

```powershell
python app.py
```

Open:

```text
http://127.0.0.1:7862/
```

## Raw Mode

Raw mode is used when `Use LLM` is unchecked.

The prompt is built as:

```text
raw prefix + selected tags + extra direction
```

The default prefix is visible in the UI and can be edited. `Clear` removes selected tags but keeps your edited prefix. `Reset Prefix` restores the configured default prefix.

## LLM Mode

LLM mode is used when `Use LLM` is checked.

The backend sends these inputs to the LLM:

- selected tags or random tags
- extra direction
- the system prompt from `prompt.txt`

The final LLM output is written to the workflow. Errors are shown in Generated Images and detailed in Run Log.

## Selected Tags Mode

Use the left browser to select tags. The right panel shows them as chips, supports removing individual tags, and generates with the current selection.

## Random Tags Mode

Switch the right-side Generation Mode to `Random Tags`.

Random mode supports:

- batch count
- artist count
- character count
- clothing count
- scene count
- action count
- style count
- lighting count
- composition count
- fixed tags chosen from the current left-side selection

Only checked fixed tags are included in random batches. The left-side selected tags are preserved when switching modes.

## Run Log

Use the top `Run Log` button to open the log modal. It contains backend request status, LLM status, workflow writes, ComfyUI prompt ids, network errors, and exception summaries. Normal prompt results and generated images stay in the right-side generation panel.
