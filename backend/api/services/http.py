"""HTTP access to third-party providers, with one error type for callers."""

import logging

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

USER_AGENT = "weather-aware-truck-routing/1.0"


class ProviderError(Exception):
    """A provider failed or refused the request."""

    def __init__(self, provider: str, detail: str, status: int | None = None):
        super().__init__(f"{provider}: {detail}")
        self.provider = provider
        self.detail = detail
        self.status = status


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    retry = Retry(
        total=2,
        backoff_factor=0.4,
        status_forcelist=(502, 503, 504),
        allowed_methods=None,  # Valhalla queries are read-only POSTs
        raise_on_status=False,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    return session


_session = _build_session()


def fetch_json(provider: str, method: str, url: str, *, timeout: float = 15, **kwargs):
    try:
        response = _session.request(method, url, timeout=timeout, **kwargs)
    except requests.RequestException as error:
        logger.warning("%s unreachable: %s", provider, error)
        raise ProviderError(provider, "could not be reached") from error
    if not response.ok:
        logger.warning("%s returned %s: %.300s", provider, response.status_code, response.text)
        raise ProviderError(provider, f"returned HTTP {response.status_code}", response.status_code)
    try:
        return response.json()
    except ValueError as error:
        raise ProviderError(provider, "returned invalid JSON") from error
