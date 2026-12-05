# Changelog

All notable changes to `scrapier-rumble-search` are recorded here. This
project follows [Semantic
Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-10-28

First release. Wraps the `rumble-search` endpoint.

### Added

- `RumbleSearch` and `AsyncRumbleSearch`, with identical surfaces.
- `search`, `iter_search` and `search_page`, bounded by `max_items` and `max_pages`, with a repeated-cursor guard so a server that re-serves a cursor cannot bill an endless loop.
- `bulk()` and `job()` for the v1 background job form, with `Job`/`AsyncJob` handles that poll, wait and reattach by id.
- A typed error hierarchy under `ScrapierError`, including `InsufficientCreditsError` carrying `.balance` and `.required`, and `RateLimitError` carrying `.retry_after`. 429/503/5xx and transport failures retry with jittered backoff; 400/401/404 and a 402 about the balance do not.
- `scrapier-rumble-search` command-line tool, JSON-only on stdout.
- `fetch()` as an escape hatch for parameters not yet wrapped.
- `py.typed`, so type checkers see the annotations.

### Renamed parameters

The wire name is kept in `_params.py` and nowhere else:

- `query` for the wire's `queries`.

### Notes on the API

Measured against the live endpoint and documented in the README rather
than smoothed over:

- **One search returns five different result lists.** ``videos`` is what
the client walks; ``channels``, ``shorts``, ``playlists`` and ``lives``
arrive in the same envelope and are read with the helper methods. Only
``videos`` paginates.

- **Every count comes as a number and a string.** ``viewCountInt`` is an
integer and ``viewCountText`` is Rumble's display form; the same applies
to ``publishedAt`` and ``publishedText``. Use the ``Int`` and ``At``
fields for arithmetic -- parsing the text forms breaks on localisation.

- **Shorts and videos use different duration fields.** A short has
``durationSeconds`` (a number) while a video has ``duration``. Writing
one parser for both rows will trip on it.

- ``playlists`` and ``lives`` were both empty for a broad query when
measured -- empty is normal, not a failure.

- **The bulk job caps at 1,000 results per input**, lower than the rest
of this family.

[0.1.0]: https://github.com/devscraper-007/scrapier-rumble-search/releases/tag/v0.1.0
