"""Review which frozen permissions and candidate material reached the delivery."""

from ..dispatch import bundle, validate
from ..intake import snapshot
from ..vault import Invalid, fingerprint, integer


def compare_origin(vault, name):
    package = validate(bundle(vault, name))
    source = snapshot(vault, name)
    if package['basis'] != source['basis']:
        raise Invalid('package belongs to a different frozen origin')
    if package['mode'] == 'final':
        return dict(pool=name, seal=package['seal'], inspectable=False, count=package['count'])
    rights = source['layout']['owners']
    permitted = {key: [owner for owner in owners if rights[owner] == 'portable']
                 for key, owners in source['support'].items()}
    missing = []
    unexpected = []
    mismatched = []
    for key, owners in permitted.items():
        if not owners:
            continue
        carried = package['support'].get(key, [])
        missing.extend([key, owner] for owner in owners if owner not in carried)
    for key, carried in package['support'].items():
        unexpected.extend([key, owner] for owner in carried if owner not in permitted.get(key, []))
        if package['entries'][key] != source['candidates'].get(key):
            mismatched.append(key)
    return dict(pool=name, seal=package['seal'], inspectable=True, count=package['count'],
                missing=sorted(missing), unexpected=sorted(unexpected), mismatched=sorted(mismatched))


def witness_page(vault, name, offset=0, limit=25):
    offset = integer(offset, 'offset', 0, 4096)
    limit = integer(limit, 'page size', 1, 100)
    package = bundle(vault, name)
    if package['mode'] not in ('portable', 'sealed'):
        raise Invalid('final package carries no witness index')
    rows = []
    for key, owners in sorted(package['support'].items()):
        rows.append(dict(key=key, owners=owners, payload=fingerprint(package['entries'][key])))
    following = offset + limit if offset + limit < len(rows) else None
    return dict(pool=name, seal=package['seal'], next=following, rows=rows[offset:offset + limit])


def license_profile(vault, name):
    package = bundle(vault, name)
    if package['mode'] == 'final':
        return dict(pool=name, seal=package['seal'], attributed=False, count=package['count'])
    histogram = {}
    owners = {}
    for witnesses in package['support'].values():
        width = str(len(witnesses))
        histogram[width] = histogram.get(width, 0) + 1
        for owner in witnesses:
            owners[owner] = owners.get(owner, 0) + 1
    return dict(pool=name, seal=package['seal'], attributed=True, count=package['count'],
                by_sources=histogram, by_owner=owners)
