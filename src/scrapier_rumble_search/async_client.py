"""Asynchronous client for ``rumble-search``.

A mirror of :mod:`scrapier_rumble_search.client`: same method names,
same arguments, same return shapes, awaited. The two send byte-identical
payloads because both build them through
:mod:`scrapier_rumble_search._params`, and a test asserts the two
surfaces stay in step.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Union

import httpx

from . import _endpoints as ep
from . import _http
from . import _params as p
from .jobs import AsyncJob
from .models import Page
from .client import _UNLOCKED

__all__ = ["AsyncRumbleSearch"]


class AsyncRumbleSearch:
    """Search Rumble for videos, channels, shorts and live streams.

    Searches Rumble and walks the video results, twenty-five a page.

    The same request also returns matching **channels**, **shorts**,
    **playlists** and **live streams** in the same envelope -- read them
    with the helper methods rather than paying for four more searches.

    Every call is authenticated with your Scrapier API key, sent in the
    ``X-API-Key`` header. The key is read from the ``api_key`` argument
    or, failing that, the ``SCRAPIER_API_KEY`` environment variable.

    ::

        async with AsyncRumbleSearch() as client:
            for video in await client.iter_search("cat", max_items=75):
                print(video["viewCountInt"], video["title"][:50])

            # the same request already found these
            for channel in await client.channels("cat"):
                print(channel["followersInt"], channel["handle"])

    Worth knowing before you parse the output:

    * **One search returns five different result lists.** ``videos`` is what
      the client walks; ``channels``, ``shorts``, ``playlists`` and ``lives``
      arrive in the same envelope and are read with the helper methods. Only
      ``videos`` paginates.

    * **Every count comes as a number and a string.** ``viewCountInt`` is an
      integer and ``viewCountText`` is Rumble's display form; the same applies
      to ``publishedAt`` and ``publishedText``. Use the ``Int`` and ``At``
      fields for arithmetic -- parsing the text forms breaks on localisation.

    * **Shorts and videos use different duration fields.** A short has
      ``durationSeconds`` (a number) while a video has ``duration``. Writing
      one parser for both rows will trip on it.

    * ``playlists`` and ``lives`` were both empty for a broad query when
      measured -- empty is normal, not a failure.

    * **The bulk job caps at 1,000 results per input**, lower than the rest of
      this family.

    Args:
        api_key: Your Scrapier key. Defaults to ``$SCRAPIER_API_KEY``.
        base_url: API root. Defaults to ``$SCRAPIER_BASE_URL`` or
            ``https://proxy.scrapier.io``.
        timeout: Per-request read timeout in seconds. The server allows
            itself 90s for this endpoint.
        max_retries: Retries for 429/503/5xx and transport failures, with
            jittered backoff that honours ``Retry-After``.
        http_client: An ``httpx.AsyncClient`` to reuse.
            When given, the caller owns closing it; otherwise this client
            manages its own.

    Raises:
        ConfigurationError: No API key was found.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 150.0,
        max_retries: int = 3,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._config = _http.Config.build(api_key, base_url, timeout, max_retries)
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            timeout=self._config.http_timeout()
        )

    # ── lifecycle ─────────────────────────────────────────────────────────
    @property
    def base_url(self) -> str:
        return self._config.base_url

    async def aclose(self) -> None:
        """Close the underlying connection pool, if this client owns it."""
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "AsyncRumbleSearch":
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        await self.aclose()

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<AsyncRumbleSearch base_url={self._config.base_url!r}>"

    # ── transport ─────────────────────────────────────────────────────────
    async def _send(self, endpoint: str, request: Dict[str, Any]) -> Dict[str, Any]:
        """Send one request, retrying what is worth retrying."""
        headers = dict(self._config.headers())
        headers.update(request.pop("headers", None) or {})
        attempt = 0
        while True:
            response: Optional[httpx.Response] = None
            try:
                response = await self._client.request(
                    headers=headers, timeout=self._config.http_timeout(), **request
                )
            except httpx.HTTPError as exc:
                if not _http.should_retry(None, attempt, self._config.max_retries):
                    raise _http.wrap_transport_error(exc, endpoint) from exc
            else:
                if not _http.should_retry(response, attempt, self._config.max_retries):
                    return _http.raise_for_response(response, endpoint)
            await asyncio.sleep(_http.backoff_delay(attempt, response))
            attempt += 1

    # ── account ───────────────────────────────────────────────────────────
    async def account(self) -> Dict[str, Any]:
        """Who your Scrapier key belongs to, and what it has left. Free."""
        return await self._send("me", _http.account_request(self._config))

    async def credits(self) -> Optional[int]:
        """Credit balance on this key, or ``None`` if the API did not report one."""
        return ((await self.account()).get("credits") or {}).get("balance")

    # ── generic access ────────────────────────────────────────────────────
    async def fetch(
        self,
        params: Optional[Dict[str, Any]] = None,
        *,
        method: str = "POST",
    ) -> Page:
        """Call the endpoint with a raw payload and return one :class:`Page`."""
        body = await self._send(
            ep.SLUG, _http.v2_request(self._config, ep.SLUG, params or {}, method)
        )
        return _http.to_page(body, ep.SLUG, ep.ITEMS_KEY)

    async def _page(
        self, params: Dict[str, Any], method: str, items_key: Optional[str] = None
    ) -> Page:
        body = await self._send(
            ep.SLUG, _http.v2_request(self._config, ep.SLUG, params, method)
        )
        return _http.to_page(body, ep.SLUG, items_key or ep.ITEMS_KEY)

    async def _walk(
        self,
        params: Dict[str, Any],
        *,
        max_items: Optional[int],
        max_pages: Optional[int],
        method: str,
        items_key: Optional[str] = None,
        carry: Sequence[str] = (),
    ) -> AsyncIterator[Dict[str, Any]]:
        """Yield rows across pages until the cursor runs out."""
        if max_items is not None and max_items <= 0:
            return
        keep = tuple(_UNLOCKED) + tuple(carry)
        carried = {k: params[k] for k in keep if params.get(k) is not None}
        taken, pages, seen_cursors = 0, 0, set()
        while True:
            page = await self._page(params, method, items_key)
            pages += 1
            rows, hit_limit = _http.truncate(page.items, max_items, taken)
            for row in rows:
                yield row
            taken += len(rows)
            if hit_limit or not page.has_more:
                return
            if max_pages is not None and pages >= max_pages:
                return
            cursor = page.next_cursor
            if cursor in seen_cursors:
                return
            seen_cursors.add(cursor)
            params = dict(carried, cursor=cursor)

    @staticmethod
    async def _collect(rows: AsyncIterator[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [row async for row in rows]

    # ── bulk jobs ─────────────────────────────────────────────────────────
    async def _poll(self, job_id: str) -> Dict[str, Any]:
        return await self._send(
            f"jobs/{job_id}", _http.job_request(self._config, job_id)
        )

    async def job(self, job_id: str) -> AsyncJob:
        """Re-attach to a job submitted earlier, by id, and poll it once."""
        handle = AsyncJob({"job": {"job_id": job_id}}, self._poll)
        return await handle.refresh()

    async def search_page(
        self,
        query: Optional[str] = None,
        *,
        cursor: Optional[str] = None,
        use_proxy: Optional[bool] = None,
        raw_data: Optional[bool] = None,
        method: str = "POST",
    ) -> Page:
        """One page from ``rumble-search`` - 25 rows, envelope included.

        The envelope is on :class:`Page`, so you can hold the cursor
        yourself and resume later.

        Args:
            query: The search query. Required unless ``cursor`` is given.
            cursor: ``next_cursor`` from the previous page.
        """
        p.require(query, cursor, "search_page")
        return await self._page(
            p.build(query, cursor, use_proxy, raw_data),
            method,
        )

    def iter_search(
        self,
        query: Any,
        *,
        max_items: Optional[int] = None,
        max_pages: Optional[int] = None,
        use_proxy: Optional[bool] = None,
        method: str = "POST",
    ) -> AsyncIterator[Dict[str, Any]]:
        """Walk ``rumble-search``, yielding one row at a time.

        Streaming, so you can stop early and stop paying. Bound it with
        ``max_items`` or ``max_pages``: every page is a billable
        request.

        Args:
            query: The search query.
            max_items: Stop after this many rows. Each page is a billable
                request, so this is the main control on what a walk costs.
            max_pages: Stop after this many requests.
        """
        return self._walk(
            p.build(query, None, use_proxy),
            max_items=max_items,
            max_pages=max_pages,
            method=method,
        )

    async def search(
        self,
        query: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """:meth:`iter_search` collected into a list."""
        return await self._collect(self.iter_search(query, **kwargs))

    async def channels(
        self,
        query: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """Read ``channels`` out of the response envelope.

        Matching channels, with ``followersInt``, ``handle`` and
        ``verified``. The cheap way to find creators on a topic.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.search_page(query, **kwargs)
        return list(page.data.get("channels") or [])

    async def shorts(
        self,
        query: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """Matching shorts.

        Note these carry ``durationSeconds`` where the videos carry
        ``duration``.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.search_page(query, **kwargs)
        return list(page.data.get("shorts") or [])

    async def playlists(
        self,
        query: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """Matching playlists.

        Often empty.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.search_page(query, **kwargs)
        return list(page.data.get("playlists") or [])

    async def lives(
        self,
        query: Any,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """Matching live streams.

        Often empty.

        One request. This payload sits in the envelope beside the rows and
        never paginates, so there is nothing to walk.
        """
        page = await self.search_page(query, **kwargs)
        return list(page.data.get("lives") or [])

    async def bulk(
        self,
        queries: Union[Any, Sequence[Any]],
        *,
        max_items: Optional[int] = None,
        use_proxy: Optional[bool] = None,
        idempotency_key: Optional[str] = None,
    ) -> AsyncJob:
        """Submit many inputs as one background job.

        Where :meth:`search` runs one scrape inside the HTTP request,
        this queues the work and hands back a
        :class:`~scrapier_rumble_search.jobs.AsyncJob` to poll - the
        right shape for hundreds of inputs.

        ::

            job = await client.bulk([...], max_items=1000)
            rows = await job.wait(timeout=1800)

        Args:
            queries: One input or a sequence of them.
            max_items: Rows per input, up to 1,000.
            idempotency_key: Sent as an ``Idempotency-Key`` header for
                first-party callers that honour it. Measured against
                ``proxy.scrapier.io`` it makes no difference, because
                dedupe there is already keyed on the parameters.

        Submits are deduplicated server-side on the request's own
        parameters, so an identical request returns the job the first
        one created - **including when that job failed**. Vary a
        parameter to force a fresh attempt.
        """
        body = await self._send(
            ep.SLUG,
            _http.v1_request(
                self._config,
                ep.SLUG,
                p.bulk_build(
                    queries,
                    max_items,
                    use_proxy,
                ),
                idempotency_key,
            ),
        )
        return AsyncJob(body, self._poll)
