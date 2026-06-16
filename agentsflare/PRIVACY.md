# Privacy Policy

The AgentsFlare model provider plugin acts as a thin client to the AgentsFlare
OpenAI-compatible API gateway.

## Data the plugin handles

- **Credentials** — the API Base URL and Virtual Key you enter are stored by your Dify
  instance and sent to AgentsFlare only as the `Authorization` header when invoking a
  model. The plugin itself does not persist or transmit them anywhere else.
- **Prompts & inputs** — the messages and parameters you submit are forwarded to
  AgentsFlare to generate chat completions. They are not stored by the plugin.
- **Responses** — model outputs are returned to Dify and not retained by the plugin.

## Third-party processing

When you use this plugin, your request data is processed by AgentsFlare and, through
AgentsFlare's gateway, by the upstream model provider that serves the selected model.
Please refer to the AgentsFlare privacy policy and the upstream provider's privacy policy
for how that data is handled.

## Contact

For questions about this plugin's data handling, contact the AgentsFlare team via
https://agentsflare.com.
