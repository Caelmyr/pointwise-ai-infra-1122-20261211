"""Handoff immutable material, leaving the producer's raw pool behind."""

from fractions import Fraction
from .publish import bundle, initial_reader
from ..vault import Invalid, fingerprint, integer, slug
from ..weigh import scalars, wire


def proof_content(package):
    return {field: value for field, value in package.items() if field != 'seal'}


def validate(package):
    common = {'pool', 'basis', 'mode', 'width', 'count', 'mass', 'moments', 'vector', 'seal'}
    if not isinstance(package, dict) or package.get('mode') not in ('portable', 'final', 'sealed'):
        raise Invalid('package has an unknown mode')
    mode = package['mode']
    carries_licences = mode in ('portable', 'sealed')
    expected_fields = set(common)
    if carries_licences:
        expected_fields.update(('entries', 'support'))
    if mode == 'sealed':
        expected_fields.add('portable_fingerprint')
    if set(package) != expected_fields:
        raise Invalid('package fields do not match its mode')
    if package['seal'] != fingerprint(proof_content(package)):
        raise Invalid('package seal does not match its contents')
    slug(package['pool'], 'pool')
    check_basis(package['basis'])
    width = integer(package['width'], 'width', 1, 12)
    check_metrics(package, width)
    if carries_licences:
        validate_witnesses(package, width)
        if mode == 'portable':
            check_attested_totals(package, width)
        else:
            check_sealed_totals(package, width)
    return package


def check_basis(value):
    if not isinstance(value, str) or len(value) != 64 or any(digit not in '0123456789abcdef' for digit in value):
        raise Invalid('package does not have a frozen basis identifier')


def check_metrics(package, width):
    count = integer(package['count'], 'count', 1, 4096)
    mass = integer(package['mass'], 'scaled mass', count, count << 32)
    moments = package['moments']
    if not isinstance(moments, list) or len(moments) != width:
        raise Invalid('package moments have the wrong width or type')
    for moment in moments:
        integer(moment, 'scaled moment', -mass * 100_000, mass * 100_000)
    vector = package['vector']
    if not isinstance(vector, list) or len(vector) != width:
        raise Invalid('package vector has the wrong width')
    for coordinate in vector:
        if not isinstance(coordinate, str) or len(coordinate) > 4096 or '/' not in coordinate:
            raise Invalid('package vector must contain rational coordinates')
        try:
            observed = Fraction(coordinate)
        except (ValueError, ZeroDivisionError) as exc:
            raise Invalid('package vector must contain rational coordinates') from exc
        if abs(observed) > 100_000:
            raise Invalid('package exceeds the coordinate limit')


def check_attested_totals(package, width):
    mass, moments = scalars(package['entries'].values(), width)
    if mass != package['mass'] or moments != package['moments']:
        raise Invalid('package metric does not match the witnessed material')
    if package['vector'] != [wire(Fraction(value, mass)) for value in moments]:
        raise Invalid('package vector does not match the witnessed material')


def check_sealed_totals(package, width):
    """The detached reader cannot see terminal rows, so it checks coherence.

    The portable entries are a strict subset of the sealed joint material:
    their mass never exceeds the sealed mass, and the published rational vector
    must be exactly the sealed moments divided by the sealed mass. A fingerprint
    binds the carried portable subset itself, so neither rows nor licences can
    be tampered with after leaving the producer. Revocation later re-weights
    only the carried portable subset.
    """
    subset = dict(entries=package['entries'], support=package['support'])
    if package.get('portable_fingerprint') != fingerprint(subset):
        raise Invalid('sealed portable subset does not match its fingerprint')
    carried_mass, _ = scalars(package['entries'].values(), width)
    if carried_mass > package['mass']:
        raise Invalid('sealed package cannot carry more mass than its joint aggregate')
    expected = [wire(Fraction(value, package['mass'])) for value in package['moments']]
    if package['vector'] != expected:
        raise Invalid('sealed vector does not match the joint moments')


def validate_witnesses(package, width):
    entries = package['entries']
    support = package['support']
    if not isinstance(entries, dict) or not isinstance(support, dict) or entries.keys() != support.keys():
        raise Invalid('package keys and source support must agree')
    if len(entries) > package['count']:
        raise Invalid('portable evidence exceeds the published size')
    for key, row in entries.items():
        slug(key, 'candidate key')
        if not isinstance(row, dict) or set(row) != {'key', 'score', 'vector'} or row['key'] != key:
            raise Invalid('candidate fields do not match the key')
        integer(row['score'], 'score', -16, 16)
        vector = row['vector']
        if not isinstance(vector, list) or len(vector) != width:
            raise Invalid('candidate vector has the wrong width')
        for coordinate in vector:
            integer(coordinate, 'coordinate', -100_000, 100_000)
        sources = support[key]
        if not isinstance(sources, list) or not sources or len(sources) > 24:
            raise Invalid('candidate lacks source support')
        for owner in sources:
            slug(owner, 'owner')
        if len(set(sources)) != len(sources):
            raise Invalid('candidate has duplicate owner support')


def load_package(vault, name, package):
    package = validate(package)
    if name != package['pool']:
        raise Invalid('package belongs to another pool')
    initial = initial_reader(package)
    with vault.edit('readers', name, create=initial) as reader:
        if reader['package']['seal'] != package['seal']:
            raise Invalid('this reader has another published package')
        return dict(pool=name, seal=package['seal'], mode=package['mode'], active=len(reader['active']),
                    transactions=len(reader['transactions']))


def export(vault, name):
    package = bundle(vault, name)
    return validate(package)
