"""Private, resumable human review of a frozen label sample."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from random import Random
from secrets import token_urlsafe

from flask import Flask, abort, redirect, render_template, request, url_for

ASSETS = Path(__file__).resolve().parent
KINDS = ("topic", "event")
ORIGINS = ("gold", "predicted")
DATABASE_NAME = "label-review.sqlite3"


def balanced_sample(candidates, count, rng):
    """Alternate origins where possible and skip identical article sets."""
    buckets = {
        origin: sorted(
            (row for row in candidates if row["origin"] == origin),
            key=lambda row: str(row["group"]),
        )
        for origin in ORIGINS
    }
    for bucket in buckets.values():
        rng.shuffle(bucket)
    selected, seen = [], set()
    while len(selected) < count and any(buckets.values()):
        for bucket in buckets.values():
            while bucket and len(selected) < count:
                row = bucket.pop()
                members = frozenset(row["article_ids"])
                if members not in seen:
                    seen.add(members)
                    selected.append(row)
                    break
    return selected


def variants(row, rng):
    central = row["label_title"] or row["baseline_title"]
    labels = (
        ("current", row["baseline_title"], ()),
        ("title", central, ()),
        ("title_tags", central, tuple(row["label_tags"])),
    )
    distinct = {}
    for method, title, tags in labels:
        key = (title, tags)
        if key not in distinct:
            distinct[key] = {"id": f"{rng.getrandbits(96):024x}", "title": title, "tags": tags, "methods": []}
        distinct[key]["methods"].append(method)
    return list(distinct.values())


def review_case(row, details, rng):
    event_numbers = {identifier: [] for identifier in row["article_ids"]}
    for number, event in enumerate(row["events"].values(), 1):
        for identifier in event:
            event_numbers[identifier].append(number)
    return {
        "id": f"{rng.getrandbits(96):024x}",
        "kind": row["kind"],
        "origin": row["origin"],
        "group": row["group"],
        "inferred_event_count": row["inferred_event_count"],
        "event_count": len(row["events"]),
        "articles": [
            {**details[identifier], "events": event_numbers[identifier]}
            for identifier in row["article_ids"]
        ],
        "variants": variants(row, rng),
    }


def review_order(cases, seed, reviewer):
    rng = Random(f"{seed}:reviewer:{reviewer}")
    groups = list(cases)
    rng.shuffle(groups)
    assignments = []
    for group in groups:
        order = [variant["id"] for variant in group["variants"]]
        rng.shuffle(order)
        assignments.append({"group": group["id"], "variants": order})
    return {"id": reviewer, "token": token_urlsafe(24), "assignments": assignments}


def new_sample(records, details, protocol):
    rng = Random(protocol["seed"])
    main, overlap = [], []
    candidates = [
        row for row in records if row["kind"] == "event" or len(row["events"]) >= 3
    ]
    for kind in KINDS:
        pool = [row for row in candidates if row["kind"] == kind]
        chosen = balanced_sample(pool, protocol["requested"][kind], rng)
        main.extend(chosen)
        overlap.extend(balanced_sample(chosen, ceil(len(chosen) * protocol["overlap"]), rng))
    if not main:
        raise ValueError("The verification window has no eligible groups")
    cases = {
        (row["kind"], row["origin"], row["group"]): review_case(row, details, rng)
        for row in main
    }
    repeated = [cases[row["kind"], row["origin"], row["group"]] for row in overlap]
    return {
        "protocol": protocol,
        "groups": list(cases.values()),
        "reviewers": [
            review_order(cases.values(), protocol["seed"], 1),
            review_order(repeated, protocol["seed"], 2),
        ],
    }


def connect(path, *, create=False):
    return sqlite3.connect(path.absolute().as_uri() + ("?mode=rwc" if create else "?mode=rw"), uri=True, timeout=10)


def freeze_sample(path, records, details, protocol):
    """Freeze the shared groups and both independent orders before any rating."""
    with closing(connect(path, create=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS review_batch (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                payload TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS review_ratings (
                reviewer INTEGER NOT NULL CHECK (reviewer IN (1, 2)),
                group_id TEXT NOT NULL,
                variant_id TEXT NOT NULL,
                representative TEXT NOT NULL CHECK (representative IN ('yes', 'partly', 'no')),
                generic INTEGER NOT NULL CHECK (generic IN (0, 1)),
                tags_useful INTEGER CHECK (tags_useful IN (0, 1)),
                updated_at TEXT NOT NULL,
                PRIMARY KEY (reviewer, group_id, variant_id)
            ) WITHOUT ROWID
        """)
        previous = db.execute("SELECT payload FROM review_batch WHERE id = 1").fetchone()
        if previous:
            sample = json.loads(previous[0])
            if sample["protocol"] != protocol:
                raise ValueError("A review sample is already frozen with different inputs")
            return sample
        sample = new_sample(records, details, protocol)
        db.execute("INSERT INTO review_batch VALUES (1, ?)", (json.dumps(sample, ensure_ascii=False),))
        return sample


def prepare_summary(sample):
    primary, secondary = sample["reviewers"]
    common = {row["group"] for row in secondary["assignments"]}
    return {
        "sample": {kind: dict(Counter(group["origin"] for group in sample["groups"]
                                     if group["kind"] == kind)) for kind in KINDS},
        "reviewer_1": len(primary["assignments"]),
        "reviewer_2": len(secondary["assignments"]),
        "overlap": {kind: sum(group["kind"] == kind and group["id"] in common for group in sample["groups"])
                    for kind in KINDS},
        "seed": sample["protocol"]["seed"],
    }


def load_sample(path):
    with closing(connect(path)) as db:
        row = db.execute("SELECT payload FROM review_batch WHERE id = 1").fetchone()
    if row is None:
        raise ValueError("No frozen sample is available")
    return json.loads(row[0])


def completed_groups(path, reviewer):
    with closing(connect(path)) as db:
        return {group for group, in db.execute(
            "SELECT DISTINCT group_id FROM review_ratings WHERE reviewer = ?", (reviewer,),
        )}


def ratings(path, reviewer, group):
    with closing(connect(path)) as db:
        rows = db.execute("""
            SELECT variant_id, representative, generic, tags_useful
            FROM review_ratings WHERE reviewer = ? AND group_id = ?
        """, (reviewer, group))
        return {
            variant: {"representative": representative, "generic": str(generic),
                      "tags_useful": "" if useful is None else str(useful)}
            for variant, representative, generic, useful in rows
        }


def submitted_ratings(form, choices):
    values, valid = {}, True
    for choice in choices:
        identifier = choice["id"]
        fields = ("representative", "generic", "tags_useful") if choice["tags"] else ("representative", "generic")
        allowed = ({"yes", "partly", "no"}, {"0", "1"}, {"0", "1"})
        values[identifier] = {}
        for field, accepted in zip(fields, allowed):
            value = form.get(f"{identifier}-{field}", "")
            values[identifier][field] = value
            valid &= value in accepted
    return values, valid


def save_ratings(path, reviewer, group, values):
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    with closing(connect(path)) as db, db:
        db.executemany("""
            INSERT INTO review_ratings VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reviewer, group_id, variant_id) DO UPDATE SET
                representative = excluded.representative, generic = excluded.generic,
                tags_useful = excluded.tags_useful, updated_at = excluded.updated_at
        """, (
            (reviewer, group, variant, answer["representative"], int(answer["generic"]),
             int(answer["tags_useful"]) if "tags_useful" in answer else None, stamp)
            for variant, answer in values.items()
        ))


def create_app(database):
    sample = load_sample(database)
    groups = {group["id"]: group for group in sample["groups"]}
    reviewers = {reviewer["token"]: reviewer for reviewer in sample["reviewers"]}
    app = Flask(__name__, template_folder=str(ASSETS / "label_review_templates"),
                static_folder=str(ASSETS / "label_review_static"), static_url_path="/assets")

    @app.after_request
    def private_response(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    def session_for(token):
        reviewer = reviewers.get(token)
        if reviewer is None:
            abort(404)
        return reviewer

    @app.get("/")
    def index():
        return render_template("start.html")

    @app.get("/r/<token>/")
    def overview(token):
        reviewer = session_for(token)
        completed = completed_groups(database, reviewer["id"])
        assignments = [
            {"position": position, "kind": groups[item["group"]]["kind"],
             "done": item["group"] in completed}
            for position, item in enumerate(reviewer["assignments"], 1)
        ]
        first_pending = next((item["position"] for item in assignments if not item["done"]), None)
        return render_template("overview.html", token=token, assignments=assignments,
                               completed=len(completed), first_pending=first_pending)

    @app.route("/r/<token>/groups/<int:position>", methods=["GET", "POST"])
    def review(token, position):
        reviewer = session_for(token)
        order = reviewer["assignments"]
        if not 1 <= position <= len(order):
            abort(404)
        assignment = order[position - 1]
        group = groups[assignment["group"]]
        available = {item["id"]: item for item in group["variants"]}
        choices = [
            {key: available[identifier][key] for key in ("id", "title", "tags")}
            for identifier in assignment["variants"]
        ]
        error = False
        if request.method == "POST":
            values, valid = submitted_ratings(request.form, choices)
            if valid:
                save_ratings(database, reviewer["id"], group["id"], values)
                done = completed_groups(database, reviewer["id"])
                remaining = [index for index, item in enumerate(order, 1) if item["group"] not in done]
                next_group = next((index for index in remaining if index > position), None)
                if remaining:
                    return redirect(url_for("review", token=token, position=next_group or remaining[0]), code=303)
                return redirect(url_for("overview", token=token), code=303)
            error = True
        else:
            values = ratings(database, reviewer["id"], group["id"])
        return render_template(
            "group.html", token=token, position=position, total=len(order), choices=choices,
            kind=group["kind"], articles=group["articles"], event_count=group["event_count"], values=values,
            error=error, saved=bool(values) and request.method == "GET",
        ), 400 if error else 200

    return app


def serve_review(database, port):
    from waitress import serve

    serve(create_app(database), host="127.0.0.1", port=port, threads=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8878)
    args = parser.parse_args()
    serve_review(args.database, args.port)
