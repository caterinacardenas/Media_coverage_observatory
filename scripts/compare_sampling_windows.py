#!/usr/bin/env python3
"""Confronta finestre GNews con lo stesso budget, senza salvare articoli o chiavi."""

import argparse
import json
import os
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from observatory.models import Window, utc_text
from observatory.sources import GNews, Sampling


def run_strategy(key, sampling, windows):
    source = GNews(key, sampling)
    articles = {}
    publishers = set()
    scopes = []
    started = time.monotonic()
    for window in windows:
        result = source.collect(window)
        for article in result.articles:
            articles[article.canonical_url] = article
            publishers.add(article.domain)
        for scope in result.scopes:
            scopes.append({
                "window_start": utc_text(window.start),
                "window_end": utc_text(window.end),
                "scope": scope.scope,
                "reported": scope.reported,
                "received": scope.received,
                "requests": scope.requests,
                "filtered": scope.filtered,
                "limited": scope.limited,
                "error": scope.error,
            })
    return {
        "requests": sum(scope["requests"] for scope in scopes),
        "reported_total": sum(scope["reported"] or 0 for scope in scopes),
        "received": sum(scope["received"] for scope in scopes),
        "unique_articles": len(articles),
        "distinct_publishers": len(publishers),
        "filtered": sum(scope["filtered"] for scope in scopes),
        "limited_scopes": sum(scope["limited"] for scope in scopes),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "scopes": scopes,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    key = os.getenv("GNEWS_API_KEY", "").strip()
    if not key:
        raise SystemExit("Set GNEWS_API_KEY")

    selection = Sampling.from_env()
    if selection.pages < 2:
        selection = replace(selection, pages=2)
    day_window = Window.for_day(args.day)
    midpoint = day_window.start + (day_window.end - day_window.start) / 2
    full = run_strategy(key, replace(selection, pages=2), [day_window])
    split = run_strategy(
        key,
        replace(selection, pages=1),
        [Window(day_window.start, midpoint), Window(midpoint, day_window.end)],
    )
    if full["requests"] != split["requests"]:
        raise RuntimeError("Strategies did not use the same request budget")
    print(json.dumps({
        "day": args.day.isoformat(),
        "method": selection.method,
        "full_day_two_pages": full,
        "two_half_days_one_page_each": split,
    }, indent=2))


if __name__ == "__main__":
    main()
