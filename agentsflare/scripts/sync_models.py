#!/usr/bin/env python3
"""Sync AgentsFlare predefined LLM model YAMLs from the public models API.

AgentsFlare publishes its catalogue at ``/public/v1/models`` (an OpenAI-style
``{"object": "list", "data": [...]}`` payload, but with extra metadata:
context/output limits, per-meter pricing, and IO modalities). This script turns
that catalogue into Dify *predefined* LLM model files under ``models/llm/``.

It only emits chat LLMs — models that take text/image in and produce text out.
Image / video / audio generators in the catalogue are skipped (the plugin is
LLM-chat-only), so they neither get a YAML nor break the predefined list.

Usage:
    python scripts/sync_models.py                # use the default test endpoint
    python scripts/sync_models.py --url <URL>    # override the catalogue URL
    python scripts/sync_models.py --dry-run      # print what would change only

Re-running is idempotent: files for models no longer in the catalogue are
removed, so the generated set always mirrors the API.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from urllib.error import URLError

DEFAULT_URL = "https://api.test.agentsflare.com/public/v1/models"

# Where the predefined LLM YAMLs live, relative to this script (.../models/llm).
LLM_DIR = Path(__file__).resolve().parent.parent / "models" / "llm"

# Output modalities that disqualify a model as a chat LLM. ``image`` is *not*
# here: vision chat models (e.g. grok-4) report output ["text", "image"] yet are
# real chat LLMs; true image generators are caught by MEDIA_NAME_MARKERS below.
MEDIA_OUTPUT_MODALITIES = {"video", "audio"}

# Name markers for media families the catalogue sometimes mislabels as text
# output (e.g. kling / vidu / wan video models reporting output: ["text"]).
MEDIA_NAME_MARKERS = (
    "seedream",
    "seededit",
    "dreamina",
    "seedance",
    "sora",
    "veo-",
    "kling",
    "vidu",
    "wan2",
    "wan-",
    "hailuo",
    "realtime",
    "-tts",
    "gpt-image",
    "-image",
    "image-preview",
)


def is_chat_llm(model: dict) -> bool:
    """True if this catalogue entry is a text-producing chat LLM."""
    model_id = str(model.get("id", "")).lower()
    if any(marker in model_id for marker in MEDIA_NAME_MARKERS):
        return False

    io = model.get("ioModalities")
    if io:  # modality info present — trust it
        outputs = set(io.get("output") or [])
        if outputs & MEDIA_OUTPUT_MODALITIES:
            return False
        if "text" not in outputs:
            return False
    # io is None/empty: no modality info — already passed the media name filter.
    return True


def has_vision(model: dict) -> bool:
    io = model.get("ioModalities")
    if not io:
        return False
    return "image" in set(io.get("input") or [])


def _meter_price(model: dict, meter_id: str) -> str | None:
    """Return the per-1M-token price for a meter id, as a plain string."""
    meters = (model.get("pricing") or {}).get("default", {}).get("meters") or []
    for meter in meters:
        if meter.get("meterId") == meter_id:
            rules = meter.get("rules") or []
            if rules and "price" in rules[0]:
                # Drop trailing ".0" so 25.0 -> "25", but keep 1.25 intact.
                price = rules[0]["price"]
                return f"{price:g}"
    return None


def _yaml_str(value: str) -> str:
    """Quote a scalar for YAML when it isn't safely bare."""
    if value == "" or any(c in value for c in ":#{}[],&*!|>'\"%@`") or value != value.strip():
        return json.dumps(value)  # JSON strings are valid YAML double-quoted scalars
    return value


def render_model_yaml(model: dict) -> str:
    model_id = model["id"]
    context_size = int(model.get("contextLimit") or 4096)
    output_limit = int(model.get("outputLimit") or 4096)

    features = ["agent-thought", "tool-call", "stream-tool-call"]
    if has_vision(model):
        features.insert(1, "vision")

    lines: list[str] = []
    lines.append(f"model: {_yaml_str(model_id)}")
    lines.append("label:")
    lines.append(f"  en_US: {_yaml_str(model_id)}")
    lines.append("model_type: llm")
    lines.append("features:")
    lines.extend(f"  - {feature}" for feature in features)
    lines.append("model_properties:")
    lines.append("  mode: chat")
    lines.append(f"  context_size: {context_size}")
    lines.append("parameter_rules:")
    lines.append("  - name: temperature")
    lines.append("    use_template: temperature")
    lines.append("  - name: top_p")
    lines.append("    use_template: top_p")
    lines.append("  - name: frequency_penalty")
    lines.append("    use_template: frequency_penalty")
    lines.append("  - name: presence_penalty")
    lines.append("    use_template: presence_penalty")
    lines.append("  - name: max_tokens")
    lines.append("    use_template: max_tokens")
    lines.append(f"    default: {min(4096, output_limit)}")
    lines.append("    min: 1")
    lines.append(f"    max: {output_limit}")

    input_price = _meter_price(model, "input_tokens")
    output_price = _meter_price(model, "output_tokens")
    if input_price is not None and output_price is not None:
        lines.append("pricing:")
        lines.append(f"  input: '{input_price}'")
        lines.append(f"  output: '{output_price}'")
        lines.append("  unit: '0.000001'")
        lines.append("  currency: USD")

    return "\n".join(lines) + "\n"


def fetch_catalogue(url: str) -> list[dict]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "agentsflare-dify-sync/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.load(resp)
    except (URLError, TimeoutError) as exc:
        raise SystemExit(f"error: could not reach {url}: {exc}")
    except json.JSONDecodeError as exc:
        raise SystemExit(f"error: {url} returned non-JSON: {exc}")

    data = payload.get("data")
    if not isinstance(data, list):
        raise SystemExit("error: catalogue payload missing a 'data' list")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL, help="catalogue URL")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report changes without writing files",
    )
    args = parser.parse_args()

    catalogue = fetch_catalogue(args.url)
    chat_models = [m for m in catalogue if is_chat_llm(m)]
    skipped = [m["id"] for m in catalogue if not is_chat_llm(m)]

    LLM_DIR.mkdir(parents=True, exist_ok=True)
    wanted_files: set[str] = set()
    written = 0
    for model in sorted(chat_models, key=lambda m: m["id"].lower()):
        filename = f"{model['id']}.yaml"
        wanted_files.add(filename)
        content = render_model_yaml(model)
        path = LLM_DIR / filename
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        written += 1
        if args.dry_run:
            print(f"  would write {filename}")
        else:
            path.write_text(content, encoding="utf-8")

    # Remove stale YAMLs for models that left the catalogue.
    removed = 0
    for path in LLM_DIR.glob("*.yaml"):
        if path.name not in wanted_files:
            removed += 1
            if args.dry_run:
                print(f"  would remove {path.name}")
            else:
                path.unlink()

    print(
        f"catalogue: {len(catalogue)} models | "
        f"chat LLMs: {len(chat_models)} | skipped (media/non-chat): {len(skipped)}"
    )
    print(f"{'(dry-run) ' if args.dry_run else ''}wrote/updated: {written} | removed: {removed}")
    if skipped:
        print("skipped:", ", ".join(sorted(skipped, key=str.lower)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
