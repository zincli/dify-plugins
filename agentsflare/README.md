# AgentsFlare

Use models served through the [AgentsFlare](https://agentsflare.com) gateway inside Dify.
AgentsFlare exposes a unified **OpenAI-compatible** endpoint; you authenticate with a
**Virtual Key**, and the gateway resolves the real upstream provider, handles aggregation,
quota, billing, and usage logging.

- **Source repository:** https://github.com/zincli/dify-plugins (`agentsflare/`)

## Features

- **LLM chat** — chat & completion models via the gateway's `/v1/chat/completions`
  endpoint (streaming + non-streaming). Function/tool calling, vision, and structured
  output are configurable per model.
- **Customizable models** — add any model id available to your Virtual Key; no plugin
  update is needed as AgentsFlare adds models.
- **Validated against your allow-list** — when you add a model, the plugin calls the
  gateway's OpenAI-compatible `GET /v1/models` with your Virtual Key. It confirms the key
  works and that the model is in the key's allow-list; if not, the error lists the models
  the key *can* use, so you don't have to guess ids.

> Scope: this release covers **LLM chat** only. Embedding / rerank are planned for a later
> iteration (they require the gateway to expose `/v1/embeddings`).
>
> Note: Dify's plugin SDK does not support a live, key-scoped model **dropdown** during
> setup (model lists shown in the UI are credential-less), so models are added by id and
> validated against `/v1/models` as described above.

## Setup

1. In Dify go to **Settings → Model Provider → AgentsFlare → Add Model**.
2. Fill in the credentials:
   - **Model Name** — the model id available to your Virtual Key (e.g. `claude-opus-4-8`).
   - **API Base URL** — defaults to `https://api.agentsflare.com/v1`. Change it only if you
     point at a sandbox or self-hosted gateway.
   - **Virtual Key** — your AgentsFlare Virtual Key (sent as `Authorization: Bearer …`).
   - Set the context size, max tokens, and feature toggles (function calling, vision,
     structured output) to match the model's capabilities.
3. Save — Dify validates the credentials against the AgentsFlare API.

## Alternative: zero-install fallback (Plan A)

If you don't want to install this plugin, you can use Dify's built-in
**OpenAI-API-compatible** provider: set its **API endpoint URL** to
`https://api.agentsflare.com/v1` and its **API Key** to your Virtual Key, then add models
manually. This works today but lacks AgentsFlare branding and per-model defaults — this
dedicated plugin gives a better experience.

## How it works

AgentsFlare's `/v1/chat/completions` is OpenAI-compatible, so this plugin subclasses the
Dify SDK's `OAICompatLargeLanguageModel`. Requests go to `<API Base URL>/chat/completions`
with the Virtual Key as a bearer token.

## Development

```bash
pip install -r requirements.txt
python -m main          # run the plugin locally against a Dify debug endpoint (see .env.example)
```

Project layout:

```
agentsflare/
├── manifest.yaml            # plugin metadata
├── main.py                  # entrypoint
├── requirements.txt
├── _assets/icon.svg
├── provider/
│   ├── agentsflare.yaml     # provider + customizable-model credential schema
│   └── agentsflare.py       # ModelProvider
└── models/
    └── llm/llm.py           # OAICompatLargeLanguageModel subclass
```

## Packaging

```bash
dify plugin package ./agentsflare -o agentsflare_0.0.1.difypkg
```
