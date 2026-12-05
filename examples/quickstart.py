"""Rumble Search Scraper: quickstart.

    export SCRAPIER_API_KEY=sk_live_...
    python examples/quickstart.py
"""
from scrapier_rumble_search import RumbleSearch

client = RumbleSearch()  # reads SCRAPIER_API_KEY

for video in client.iter_search("cat", max_items=75):
    print(video["viewCountInt"], video["title"][:50])

# the same request already found these
for channel in client.channels("cat"):
    print(channel["followersInt"], channel["handle"])
