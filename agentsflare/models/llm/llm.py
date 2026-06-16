from collections.abc import Generator
from urllib.parse import urljoin

import requests

from dify_plugin.entities.model.llm import LLMResult
from dify_plugin.entities.model.message import PromptMessage, PromptMessageTool
from dify_plugin.errors.model import CredentialsValidateFailedError
from dify_plugin.interfaces.model.openai_compatible.llm import OAICompatLargeLanguageModel

# How many model ids to show in the "available models" hint when validation fails.
_AVAILABLE_MODELS_PREVIEW = 50

_DEFAULT_ENDPOINT = "https://api.agentsflare.com/v1"


class AgentsFlareLargeLanguageModel(OAICompatLargeLanguageModel):
    """
    AgentsFlare LLM.

    AgentsFlare exposes an OpenAI-compatible chat/completions API, so invoke /
    streaming / token-counting / schema behaviour is inherited unchanged from
    ``OAICompatLargeLanguageModel``. The base class reads ``endpoint_url`` and
    ``api_key`` (the AgentsFlare Virtual Key) from the model credentials.

    Two things are overridden:

    1. Credential validation: instead of the base class's chat-completion "ping"
       (which spends tokens), we validate against the gateway's ``GET /v1/models``
       allow-list. This confirms the Virtual Key works and that the chosen model
       is actually available to it — and, when it is not, raises an error that
       lists the models the key *can* use, so the user does not have to guess.

    2. Credential defaulting (``_prepare_credentials``): the OpenAI-compat base
       reads ``credentials["endpoint_url"]`` and ``credentials["mode"]`` directly.
       Predefined models carry their ``mode`` in the YAML's ``model_properties``
       (not in credentials) and inherit only the provider-level creds, so we fill
       those keys in before delegating. Customizable models already set them, and
       ``setdefault`` leaves their values untouched.
    """

    @staticmethod
    def _prepare_credentials(credentials: dict) -> dict:
        prepared = dict(credentials)
        prepared.setdefault("endpoint_url", _DEFAULT_ENDPOINT)
        prepared.setdefault("mode", "chat")
        return prepared

    def _invoke(
        self,
        model: str,
        credentials: dict,
        prompt_messages: list[PromptMessage],
        model_parameters: dict,
        tools: list[PromptMessageTool] | None = None,
        stop: list[str] | None = None,
        stream: bool = True,
        user: str | None = None,
    ) -> LLMResult | Generator:
        return super()._invoke(
            model,
            self._prepare_credentials(credentials),
            prompt_messages,
            model_parameters,
            tools,
            stop,
            stream,
            user,
        )

    def get_num_tokens(
        self,
        model: str,
        credentials: dict,
        prompt_messages: list[PromptMessage],
        tools: list[PromptMessageTool] | None = None,
    ) -> int:
        return super().get_num_tokens(
            model, self._prepare_credentials(credentials), prompt_messages, tools
        )

    def validate_credentials(self, model: str, credentials: dict) -> None:
        credentials = self._prepare_credentials(credentials)
        available = self._list_available_models(credentials)
        target = credentials.get("endpoint_model_name") or model
        if target not in available:
            preview = ", ".join(available[:_AVAILABLE_MODELS_PREVIEW]) or "(none)"
            more = "" if len(available) <= _AVAILABLE_MODELS_PREVIEW else ", …"
            raise CredentialsValidateFailedError(
                f"Model '{target}' is not available for this AgentsFlare Virtual Key. "
                f"Available models: {preview}{more}"
            )

    @staticmethod
    def _list_available_models(credentials: dict) -> list[str]:
        """Fetch the Virtual Key's allow-list from the gateway's OpenAI-compatible
        ``GET {endpoint_url}/models`` and return the model ids."""
        endpoint_url = credentials.get("endpoint_url") or "https://api.agentsflare.com/v1"
        if not endpoint_url.endswith("/"):
            endpoint_url += "/"
        url = urljoin(endpoint_url, "models")

        headers = {"Accept": "application/json"}
        api_key = credentials.get("api_key")
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            response = requests.get(url, headers=headers, timeout=(10, 30))
        except requests.RequestException as e:
            raise CredentialsValidateFailedError(
                f"Could not reach AgentsFlare at {url}: {e}"
            ) from e

        if response.status_code in (401, 403):
            raise CredentialsValidateFailedError(
                "AgentsFlare rejected the Virtual Key (HTTP "
                f"{response.status_code}). Check the Virtual Key and API Base URL."
            )
        if response.status_code != 200:
            raise CredentialsValidateFailedError(
                f"AgentsFlare GET /models failed (HTTP {response.status_code}): "
                f"{response.text[:200]}"
            )

        try:
            data = response.json().get("data", [])
        except ValueError as e:
            raise CredentialsValidateFailedError(
                f"AgentsFlare GET /models returned a non-JSON response: {e}"
            ) from e
        if not isinstance(data, list):
            raise CredentialsValidateFailedError(
                "AgentsFlare GET /models returned an unexpected shape "
                "(expected an OpenAI-style {\"data\": [...]} list)."
            )
        return [m["id"] for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)]
