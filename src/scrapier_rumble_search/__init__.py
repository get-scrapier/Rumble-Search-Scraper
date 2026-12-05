"""Official Python client for the Scrapier ``rumble-search`` endpoint.

Search Rumble for videos, channels, shorts and live streams.

Searches Rumble and walks the video results, twenty-five a page.

The same request also returns matching **channels**, **shorts**,
**playlists** and **live streams** in the same envelope -- read them
with the helper methods rather than paying for four more searches.

::

    from scrapier_rumble_search import RumbleSearch

    client = RumbleSearch(api_key="sk_live_...")   # or $SCRAPIER_API_KEY

    for video in client.iter_search("cat", max_items=75):
        print(video["viewCountInt"], video["title"][:50])

    # the same request already found these
    for channel in client.channels("cat"):
        print(channel["followersInt"], channel["handle"])

For many inputs at once there is ``client.bulk(...)``, which submits a
background job instead of paging.

:class:`AsyncRumbleSearch` is the same surface, awaited.

One package per endpoint: this one wraps ``rumble-search`` and nothing
else. See the README for the other Scrapier endpoint packages.

Create a key at https://app.scrapier.io/dashboard/api-keys.
"""
from ._endpoints import ENDPOINT, ITEMS_KEY, SLUG, BULK_INPUT_KEY
from ._http import DEFAULT_BASE_URL, ENV_API_KEY, ENV_BASE_URL
from ._version import __version__
from .async_client import AsyncRumbleSearch
from .client import RumbleSearch
from .errors import (
    APIError,
    AuthenticationError,
    BadRequestError,
    ConfigurationError,
    InsufficientCreditsError,
    JobFailedError,
    NotFoundError,
    RateLimitError,
    ScrapeTimeoutError,
    ScrapierError,
    ServerError,
    ServiceUnavailableError,
    TransportError,
)
from .jobs import AsyncJob, Job
from .models import Page

__all__ = [
    "__version__",
    "RumbleSearch",
    "AsyncRumbleSearch",
    "Page",
    "Job",
    "AsyncJob",
    "ScrapierError",
    "ConfigurationError",
    "TransportError",
    "APIError",
    "BadRequestError",
    "AuthenticationError",
    "InsufficientCreditsError",
    "NotFoundError",
    "RateLimitError",
    "ServiceUnavailableError",
    "ScrapeTimeoutError",
    "ServerError",
    "JobFailedError",
    "DEFAULT_BASE_URL",
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENDPOINT",
    "SLUG",
    "ITEMS_KEY",
    "BULK_INPUT_KEY",
]
