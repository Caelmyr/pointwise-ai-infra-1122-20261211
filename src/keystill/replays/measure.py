"""Reproduce a fan-out check and measure operator replay costs."""

from random import Random
from time import perf_counter_ns

from .. import dispatch, weigh
from ..vault import MemoryVault, canonical, integer
from .scenario import put, row


def split(rows, size):
    return {f'shard-{start // size:02d}': rows[start:start + size]
            for start in range(0, len(rows), size)}


def generated(seed, size):
    rng = Random(seed)
    rows = []
    for index in range(size):
        content = [rng.randrange(-8, 9), rng.randrange(-8, 9)]
        score = rng.randrange(-5, 6)
        rows.append(row(f'object-{index}', 'west', score, *content))
        if index % 3 == 0:
            rows.append(row(f'object-{index}', 'east', score, *content))
    return rows


def fanout(vault, name, seed=41, size=30):
    seed = integer(seed, 'seed', 0, 1_000_000)
    size = integer(size, 'items', 1, 128)
    owners = {'west': 'portable', 'east': 'portable'}
    records = generated(seed, size)
    frozen = put(vault, name, {'complete': records}, owners)
    twin = MemoryVault()
    rng = Random(seed + 1)
    rng.shuffle(records)
    altered = put(twin, name, split(records, max(1, size // 7)), owners)
    original_totals = weigh.pool_report(vault, name)
    alternate_totals = weigh.pool_report(twin, name)
    # The actual handoff must be identical even when the upstream shards change.
    dispatch.issue(vault, name, 'portable')
    dispatch.issue(twin, name, 'portable')
    original_package = dispatch.export(vault, name)
    sharded_package = dispatch.export(twin, name)
    shipped = ('mass', 'moments', 'vector', 'count')
    return dict(pool=name, seed=seed, count=size, matching_basis=frozen['basis'] == altered['basis'],
                matching_mass=original_totals['mass'] == alternate_totals['mass'],
                matching_moments=original_totals['moments'] == alternate_totals['moments'],
                matching_vector=original_totals['vector'] == alternate_totals['vector'],
                matching_package=all(original_package[field] == sharded_package[field] for field in shipped),
                package_seal=original_package['seal'],
                sharded_seal=sharded_package['seal'])


def bench(vault, rounds=3):
    rounds = integer(rounds, 'rounds', 1, 12)
    summaries = []
    for count in (24, 96):
        wire_sizes = []
        durations = []
        for run in range(rounds):
            started = perf_counter_ns()
            workspace = MemoryVault()
            entries = generated(run, count)
            put(workspace, 'stress', split(entries, 16), {'west': 'portable', 'east': 'portable'})
            transfer = dispatch.issue(workspace, 'stress', 'portable')
            wire_sizes.append(len(canonical(transfer).encode()))
            durations.append(perf_counter_ns() - started)
        durations.sort()
        summaries.append(dict(candidates=count, rounds=rounds, median_ns=durations[rounds // 2],
                              maximum_ns=durations[-1], largest_bytes=max(wire_sizes)))
    return dict(samples=summaries)
