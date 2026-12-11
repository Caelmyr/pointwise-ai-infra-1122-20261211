"""Terminal material is available only inside the sealed joint release profile."""

from ..intake import snapshot
from ..vault import Invalid, fingerprint
from ..weigh import combine

MODES = ('sealed', 'final', 'portable')


def components(pool, mode):
    """Return the entries and per-key source licences that a mode may carry."""
    registry = pool['layout']['owners']
    if mode == 'portable':
        chosen = {key: [owner for owner in sources if registry[owner] == 'portable']
                  for key, sources in pool['support'].items()}
    else:
        # ``sealed`` and ``final`` both let terminal contributions enter the
        # joint retrieval vector; only ``sealed`` also keeps portable licences.
        chosen = {key: list(sources) for key, sources in pool['support'].items()}
    support = {key: value for key, value in chosen.items() if value}
    entries = {key: pool['candidates'][key] for key in support}
    return entries, support


def release_record(pool, mode):
    if not pool['basis']:
        raise Invalid('freeze the pool before publishing')
    if mode not in MODES:
        raise Invalid('unknown package mode')
    entries, support = components(pool, mode)
    width = pool['layout']['width']
    mass, moments, vector = combine(entries, width)
    if not mass:
        raise Invalid('package contains no eligible material')
    package = dict(pool=pool['pool'], basis=pool['basis'], mode=mode, width=width,
                   count=len(entries), mass=mass, moments=moments, vector=vector)
    if mode in ('portable', 'sealed'):
        # The portable licences travel with the handoff so the receiver can
        # withdraw a source without contacting the producer's raw pool. In a
        # sealed package terminal material stays inside the aggregate only and
        # is never handed over as individually re-computable entries.
        portable_entries, portable_support = components(pool, 'portable')
        package.update(entries=portable_entries, support=portable_support)
        if mode == 'sealed':
            # Binds the carried portable subset to the sealed joint aggregate so
            # a detached reader can detect any tampering without the origin pool.
            package['portable_fingerprint'] = fingerprint(
                dict(entries=portable_entries, support=portable_support))
    package['seal'] = fingerprint(package)
    return package


def initial_reader(package):
    active = sorted(package.get('entries', []))
    return dict(package=package, active=active, retired=[], transactions={})


def issue(vault, name, mode='sealed'):
    pool = snapshot(vault, name)
    package = release_record(pool, mode)
    initial = initial_reader(package)
    with vault.edit('readers', name, create=initial) as reader:
        if reader['package']['seal'] != package['seal']:
            raise Invalid('this pool already has a different published package')
        return dict(package)


def state(vault, name):
    return vault.fetch('readers', name)


def bundle(vault, name):
    return state(vault, name)['package']
