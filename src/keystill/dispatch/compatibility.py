"""Check who can share a pool and what each package exposes to a reader."""

from ..intake import snapshot
from ..vault import Invalid
from .publish import bundle, components


def eligibility(vault, name):
    pool = snapshot(vault, name)
    full, full_support = components(pool, 'final')
    portable, portable_support = components(pool, 'portable')
    usable = {owner for witnesses in portable_support.values() for owner in witnesses}
    return dict(pool=name, basis=pool['basis'], full=len(full), portable=len(portable),
                material_excluded=sorted(full.keys() - portable.keys()),
                owner_claims=sum(map(len, full_support.values())), portable_owners=sorted(usable))


def compatibility(vault, name, client):
    if client not in ('fixed', 'revisable'):
        raise Invalid('unknown reader profile')
    package = bundle(vault, name)
    actual = 'revisable' if package['mode'] in ('portable', 'sealed') else 'fixed'
    allowed = client == 'fixed' or actual == 'revisable'
    return dict(pool=name, issued=package['mode'], client=client, readable=allowed, seal=package['seal'],
                width=package['width'], claim_count=package['count'])


def inventory(vault):
    packages = [bundle(vault, name) for name in vault.names('readers')]
    records = [dict(pool=record['pool'], mode=record['mode'], seal=record['seal'], count=record['count'])
               for record in packages]
    return dict(packages=records)


def shipping_list(vault, names):
    """Build a compact, reproducible manifest for an operator's export queue."""
    from ..vault import canonical, fingerprint, slug
    from .transport import export

    if not isinstance(names, list) or not 1 <= len(names) <= 100:
        raise Invalid('shipping manifest needs between 1 and 100 pools')
    identities = sorted({slug(value, 'pool') for value in names})
    queue = []
    for name in identities:
        package = export(vault, name)
        queue.append(dict(pool=name, seal=package['seal'], mode=package['mode'],
                          bytes=len(canonical(package).encode('utf-8')), width=package['width']))
    modes = {}
    for entry in queue:
        modes[entry['mode']] = modes.get(entry['mode'], 0) + 1
    return dict(manifest=fingerprint(queue), queue=queue, modes=modes,
                bytes=sum(entry['bytes'] for entry in queue))
