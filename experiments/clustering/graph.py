"""Sparse temporal graphs and deterministic complete or locked Leiden replay."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from heapq import nsmallest
from time import perf_counter

import igraph
import leidenalg
import numpy as np


@dataclass(frozen=True)
class Node:
    id: int
    language: str
    first: int
    last: int
    center: np.ndarray
    representative: int


@dataclass(frozen=True)
class Edge:
    left: int
    right: int
    weight: float
    pair: tuple[int, int]


@dataclass
class GraphCycle:
    at: int
    changed: dict
    removed: tuple
    graph_updates: dict
    seconds: float


@dataclass
class GraphResult:
    assignments: dict
    cycles: list
    history: list
    moved: int = 0
    existing: int = 0
    pinned: int = 0
    stability_by_cycle: list = field(default_factory=list)


def edge_key(left, right):
    return (left, right) if left < right else (right, left)


class TemporalNeighbors:
    def __init__(self, minimum, gap, k_values):
        self.minimum = minimum
        self.gap = gap
        self.k_values = sorted(k_values)
        self.nodes = {}
        self.similarities = defaultdict(dict)
        self.nearest = {k: {} for k in self.k_values}
        self.edges = {k: {} for k in self.k_values}

    def update(self, changes, removals):
        dirty = set(changes) | set(removals)
        for identifier in sorted(dirty):
            for other in tuple(self.similarities.pop(identifier, {})):
                self.similarities[other].pop(identifier, None)
                dirty.add(other)
        for identifier in removals:
            del self.nodes[identifier]
        self.nodes.update(changes)
        if changes:
            self.add_similarities(changes, dirty)
        ranked = {
            identifier: nsmallest(
                self.k_values[-1], self.similarities[identifier].items(),
                key=lambda item: (-item[1], item[0]),
            )
            for identifier in dirty if identifier in self.nodes
        }
        return {k: self.update_mutual(k, dirty, ranked) for k in self.k_values}

    def add_similarities(self, changes, dirty):
        # Preselect the union of possible candidates, then apply the exact mask
        # for each changed vertex before multiplying one small block at a time.
        changed_first = min(node.first for node in changes.values())
        changed_last = max(node.last for node in changes.values())
        eligible = [node for node in self.nodes.values()
                    if node.last >= changed_first - self.gap
                    and node.first <= changed_last + self.gap]
        vector_matrix = np.stack([node.center for node in eligible]).astype(np.float32, copy=False)
        ids = np.asarray([node.id for node in eligible])
        first = np.asarray([node.first for node in eligible])
        last = np.asarray([node.last for node in eligible])
        languages = np.asarray([node.language for node in eligible])
        changed = list(changes.values())
        for start in range(0, len(changed), 64):
            block = changed[start:start + 64]
            scores = np.stack([node.center for node in block]).astype(np.float32, copy=False) @ vector_matrix.T
            for node, row in zip(block, scores, strict=True):
                mask = ((ids != node.id) & (last >= node.first - self.gap)
                        & (first <= node.last + self.gap) & (languages == node.language)
                        & (row >= self.minimum))
                for index in np.flatnonzero(mask):
                    identifier = int(ids[index])
                    weight = min(1.0, float(row[index]))
                    self.similarities[node.id][identifier] = weight
                    self.similarities[identifier][node.id] = weight
                    dirty.add(identifier)

    def update_mutual(self, k, dirty, ranked):
        nearest, edges = self.nearest[k], self.edges[k]
        reconsider = set()
        for identifier in dirty:
            before = nearest.pop(identifier, set())
            after = {other for other, _ in ranked.get(identifier, ())[:k]}
            if identifier in self.nodes:
                nearest[identifier] = after
            reconsider.update(edge_key(identifier, other) for other in before | after)
        added, removed = [], []
        for left, right in sorted(reconsider):
            key = (left, right)
            if right in nearest.get(left, ()) and left in nearest.get(right, ()):
                a, b = self.nodes[left], self.nodes[right]
                updated = Edge(left, right, self.similarities[left][right],
                               edge_key(a.representative, b.representative))
                if edges.get(key) != updated:
                    edges[key] = updated
                    added.append(updated)
            elif key in edges:
                del edges[key]
                removed.append(key)
        return added, removed


def graph_trace(cycles, minimum, gap, k_values):
    index = TemporalNeighbors(minimum, gap, k_values)
    for at, changed, removed in cycles:
        started = perf_counter()
        updates = index.update(changed, removed)
        yield GraphCycle(at, changed, removed, updates, perf_counter() - started)


def constrain_span(groups, nodes, pinned, span):
    if span is None:
        return groups
    constrained = []
    for group in groups:
        if max(nodes[i].last for i in group) - min(nodes[i].first for i in group) <= span:
            constrained.append(group)
            continue
        fixed = [identifier for identifier in group if identifier in pinned]
        pending = sorted((i for i in group if i not in pinned), key=lambda i: (nodes[i].first, i))
        if fixed:
            first = min(nodes[i].first for i in fixed)
            last = max(nodes[i].last for i in fixed)
            if last - first > span:
                raise RuntimeError("Retained event exceeds the maximum span")
            remainder = []
            for identifier in pending:
                node = nodes[identifier]
                new_first, new_last = min(first, node.first), max(last, node.last)
                if new_last - new_first <= span:
                    fixed.append(identifier)
                    first, last = new_first, new_last
                else:
                    remainder.append(identifier)
            constrained.append(fixed)
            pending = remainder
        current, first = [], None
        for identifier in pending:
            node = nodes[identifier]
            if first is None or node.last - first > span:
                if current:
                    constrained.append(current)
                current, first = [], node.first
            current.append(identifier)
        if current:
            constrained.append(current)
    return constrained


def stable_membership(groups, previous, pinned, next_id):
    ownership = {}
    used = set()
    overlaps = []
    for index, group in enumerate(groups):
        fixed = {previous[identifier] for identifier in group if identifier in pinned}
        if len(fixed) > 1 or fixed & used:
            raise RuntimeError("Leiden moved a fixed vertex")
        if fixed:
            ownership[index] = fixed.pop()
            used.add(ownership[index])
        else:
            counts = Counter(previous[i] for i in group if i in previous)
            overlaps.extend((-count, old_id, min(group), index) for old_id, count in counts.items())
    for _, old_id, _, index in sorted(overlaps):
        if index not in ownership and old_id not in used:
            ownership[index] = old_id
            used.add(old_id)
    current = {}
    for index, group in enumerate(groups):
        if index not in ownership:
            ownership[index] = next_id
            next_id += 1
        current.update((identifier, ownership[index]) for identifier in group)
    if any(current[identifier] != previous[identifier] for identifier in pinned):
        raise RuntimeError("A fixed vertex changed its persistent event ID")
    return current, next_id


def movable_graph(nodes, edges, neighbors, previous, pinned):
    # A positive-resolution CPM move into a fixed community with no link to a
    # movable vertex cannot improve the objective. Keep the complete membership
    # of all relevant fixed communities so their CPM size penalty is exact.
    movable = nodes.keys() - pinned
    active_groups = {previous[i] for i in movable if i in previous}
    if neighbors is None:
        neighbors = defaultdict(set)
        for edge in edges.values():
            neighbors[edge.left].add(edge.right)
            neighbors[edge.right].add(edge.left)
    for i in movable:
        active_groups.update(previous[j] for j in neighbors.get(i, ()) if j in pinned)
    selected = movable | {i for i in pinned if previous[i] in active_groups}
    fixed = pinned - selected
    return (
        {i: nodes[i] for i in sorted(selected)},
        {edge_key(i, j): edges[edge_key(i, j)] for i in sorted(selected)
         for j in sorted(neighbors.get(i, ())) if i < j and j in selected},
        pinned & selected,
        {i: previous[i] for i in fixed},
    )


def leiden_partition(nodes, edges, previous, pinned, next_id, resolution, seed, span=None,
                     neighbors=None):
    outside = {}
    if pinned:
        nodes, edges, pinned, outside = movable_graph(nodes, edges, neighbors, previous, pinned)
    if not nodes:
        return outside, next_id
    ids = list(nodes)
    indices = {identifier: index for index, identifier in enumerate(ids)}
    initial = {}
    membership = []
    for identifier in ids:
        key = (True, previous[identifier]) if identifier in previous else (False, identifier)
        membership.append(initial.setdefault(key, len(initial)))
    weights = []
    endpoints = []
    for edge in edges.values():
        endpoints.append((indices[edge.left], indices[edge.right]))
        weights.append(edge.weight)
    graph = igraph.Graph(n=len(ids), edges=endpoints)
    partition = leidenalg.CPMVertexPartition(
        graph, initial_membership=membership, weights=weights, resolution_parameter=resolution,
    )
    optimizer = leidenalg.Optimiser()
    optimizer.set_rng_seed(seed)
    optimizer.optimise_partition(
        partition, n_iterations=-1, is_membership_fixed=[identifier in pinned for identifier in ids],
    )
    # Fixed memberships can leave unused community labels after a move.
    groups = [[ids[index] for index in group] for group in partition if group]
    groups = constrain_span(groups, nodes, pinned, span)
    current, next_id = stable_membership(groups, previous, pinned, next_id)
    current.update(outside)
    return current, next_id


def run_graph(trace, settings, seed, *, span=None, save_history=False, scores=None, score_pairs=None):
    nodes, edges, changed_at = {}, {}, {}
    neighbors = defaultdict(set)
    result = GraphResult({}, [], [])
    next_id = 1
    window = settings.get("movable_hours")
    for cycle in trace:
        started = perf_counter()
        nodes.update(cycle.changed)
        for identifier in cycle.removed:
            del nodes[identifier]
            changed_at.pop(identifier, None)
        added, removed = cycle.graph_updates[settings["k"]]
        cycle_scores = scores
        if score_pairs is not None and window is not None:
            pairs = [edge.pair for edge in added
                     if settings["minimum"] <= edge.weight < settings["paraphrase"]]
            if pairs:
                cycle_scores = score_pairs(pairs)
        for key in removed:
            if edges.pop(key, None) is not None:
                left, right = key
                neighbors[left].discard(right)
                neighbors[right].discard(left)
        for edge in added:
            key = (edge.left, edge.right)
            eligible = edge.weight >= settings["minimum"]
            if (eligible and window is not None and cycle_scores is not None
                    and edge.weight < settings["paraphrase"]):
                eligible = cycle_scores[edge.pair] > settings["cross_threshold"]
            if eligible:
                edges[key] = edge
                neighbors[edge.left].add(edge.right)
                neighbors[edge.right].add(edge.left)
            elif edges.pop(key, None) is not None:
                neighbors[edge.left].discard(edge.right)
                neighbors[edge.right].discard(edge.left)
        if window is not None:
            # An article never changes its graph node. At the topic level its
            # event becomes movable again when that event's membership changes.
            changed_at.update(dict.fromkeys(cycle.changed, cycle.at))
            previous = result.assignments
            existing = previous.keys() & nodes.keys()
            pinned = {i for i in existing if changed_at[i] < cycle.at - 3600 * window}
            result.assignments, next_id = leiden_partition(
                nodes, edges, previous, pinned, next_id, settings["resolution"], seed, span,
                neighbors,
            )
            moved = sum(result.assignments[i] != previous[i] for i in existing)
            result.stability_by_cycle.append((cycle.at, moved, len(existing), len(pinned)))
            result.moved += moved
            result.existing += len(existing)
            result.pinned += len(pinned)
            if save_history:
                result.history.append((cycle.at, result.assignments))
        result.cycles.append((cycle.at, cycle.seconds + perf_counter() - started))
    if window is None:
        started = perf_counter()
        if score_pairs is not None:
            scores = score_pairs([edge.pair for edge in edges.values()
                                 if edge.weight < settings["paraphrase"]])
        if scores is not None:
            edges = {key: edge for key, edge in edges.items()
                     if edge.weight >= settings["paraphrase"]
                     or scores[edge.pair] > settings["cross_threshold"]}
        result.assignments, _ = leiden_partition(
            nodes, edges, {}, set(), 1, settings["resolution"], seed, span,
        )
        if result.cycles:
            at, previous_time = result.cycles[-1]
            result.cycles[-1] = at, previous_time + perf_counter() - started
    return result


def uncertain_pairs(trace, settings):
    if settings.get("movable_hours") is None:
        final = {}
        for cycle in trace:
            additions, removals = cycle.graph_updates[settings["k"]]
            for key in removals:
                final.pop(key, None)
            final.update(((edge.left, edge.right), edge) for edge in additions)
        edges = final.values()
    else:
        edges = (edge for cycle in trace for edge in cycle.graph_updates[settings["k"]][0])
    return [edge.pair for edge in edges if settings["minimum"] <= edge.weight < settings["paraphrase"]]
