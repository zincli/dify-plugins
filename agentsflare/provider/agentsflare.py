import logging
from collections.abc import Mapping
from urllib.parse import urljoin

import requests

from dify_plugin import ModelProvider
from dify_plugin.errors.model import CredentialsValidateFailedError

logger = logging.getLogger(__name__)

_DEFAULT_ENDPOINT = "https://api.agentsflare.com/v1"


class AgentsFlareProvider(ModelProvider):
    def validate_provider_credentials(self, credentials: Mapping) -> None:
        """
        Validate provider-level credentials for the predefined-model flow.

        Predefined models share one set of provider credentials (the AgentsFlare
        Virtual Key + base URL), so we validate them here against the gateway's
        OpenAI-compatible ``GET {endpoint_url}/models`` allow-list endpoint. This
        confirms the Virtual Key works without spending tokens on a completion
        ping. (Customizable models validate themselves at the model layer.)
        """
        endpoint_url = credentials.get("endpoint_url") or _DEFAULT_ENDPOINT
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
