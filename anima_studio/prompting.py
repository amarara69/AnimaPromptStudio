import re


def tag_values(tags):
    return [tag.get("raw") or tag.get("name") for tag in tags if tag.get("raw") or tag.get("name")]


def join_prompt_parts(*parts):
    tokens = []
    for part in parts:
        if isinstance(part, (list, tuple)):
            tokens.extend(str(item).strip().strip(",") for item in part if str(item).strip())
        elif part:
            tokens.extend(piece.strip().strip(",") for piece in str(part).split(",") if piece.strip())
    return ", ".join(tokens)


def build_raw_prompt(raw_prefix, tags, extra_direction):
    return join_prompt_parts(raw_prefix, tag_values(tags), extra_direction)


def clean_llm_output(value):
    text = (value or "").strip()
    fence = re.match(r"^```(?:\w+)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    return text.strip().strip('"').strip()


def build_llm_user_message(tags, extra_direction):
    tag_text = ", ".join(tag_values(tags)) or "no selected tags"
    extra = extra_direction.strip() if extra_direction else "none"
    return (
        "Generate the final Anima prompt from these inputs.\n"
        f"Selected or random tags: {tag_text}\n"
        f"Extra direction: {extra}\n"
        "Return only the final prompt text."
    )
