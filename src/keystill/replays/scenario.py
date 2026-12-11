"""Small complete handoffs used by a shift operator to check a fresh workbench."""

from tempfile import TemporaryDirectory

from .. import audit, dispatch, intake, lookup, revoke
from ..vault import Vault


def row(key, owner, score, *vector):
    return dict(key=key, owner=owner, score=score, vector=list(vector))


def put(vault, name, pieces, owners, width=2):
    intake.open_pool(vault, name, width, owners)
    for label, rows in pieces.items():
        intake.ingest(vault, name, label, rows)
    return intake.freeze(vault, name)


def demo(vault, name):
    owners = {'north': 'portable', 'east': 'portable', 'shared': 'terminal'}
    rows = [row('glass', 'north', 0, 4, 0), row('paper', 'east', 0, 0, 4),
            row('clay', 'shared', 1, 2, 2)]
    frozen = put(vault, name, {'room-a': rows}, owners)
    package = dispatch.issue(vault, name, 'final')
    targets = [{'name': 'east', 'direction': [0, 1]}, {'name': 'sum', 'direction': [1, 1]}]
    return dict(frozen=frozen, delivered=package['seal'], visible=lookup.current(vault, name),
                ranked=lookup.rank(vault, name, targets), checked=audit.verify_delivery(vault, name))


def handoff(vault, name):
    """Redoable demonstration of the automatic ``sealed`` commitment.

    Two local libraries each hold weight 1 (score 0) material at coordinates 2
    and 6; a terminal partner contributes weight 2 (score 1) at coordinate 10.
    The sealed joint vector starts at (2 + 6 + 2*10) / 4 = 7. Withdrawing the
    first local library is settled offline from the carried portable licences;
    the terminal material can never leave the sealed aggregate, so the revised
    head drops to the remaining portable mean of 6.
    """
    owners = {'local-a': 'portable', 'local-b': 'portable', 'partner': 'terminal'}
    rows = [row('la', 'local-a', 0, 2), row('lb', 'local-b', 0, 6),
            row('tp', 'partner', 1, 10)]
    frozen = put(vault, name, {'session-piece': rows}, owners, width=1)
    package = dispatch.issue(vault, name)  # bare issue -> the sealed commitment
    initial = lookup.score(vault, name, [1])
    portable_keys = sorted(package['entries'])
    receipt = revoke.withdraw(vault, name, 'local-a', 'withdraw-local-a')
    revised = lookup.current(vault, name)
    after = lookup.score(vault, name, [1])
    repeat = revoke.withdraw(vault, name, 'local-a', 'withdraw-local-a')
    evidence = lookup.one(vault, name, 'la')
    return dict(frozen=frozen, seal=package['seal'], mode=package['mode'],
                joint_count=package['count'], portable_keys=portable_keys,
                initial_vector=package['vector'], initial_score=initial['score'],
                receipt=receipt, repeat_equal=repeat == receipt,
                revised_vector=revised['vector'], revised_mass=revised['mass'],
                revised_score=after['score'], retired=revised['retired'],
                withdrawn_evidence=evidence['state'], check=audit.verify_reader(vault, name))


def rehearse(vault, name):
    owners = {'red': 'portable', 'blue': 'portable'}
    rows = [row('display', 'red', 0, 4, 2), row('control', 'blue', 0, 0, 0)]
    put(vault, name, {'table': rows}, owners)
    dispatch.issue(vault, name, 'portable')
    transfer = dispatch.export(vault, name)
    with TemporaryDirectory(prefix='key-reader-') as directory:
        receiver = Vault(directory)
        arrival = dispatch.load_package(receiver, name, transfer)
        before = lookup.score(receiver, name, [1, 0])
        notice = dict(seal=transfer['seal'], operation='gallery-change', owner='red')
        receipt = revoke.apply_notice(receiver, name, notice)
        reopened = Vault(directory)
        after = lookup.score(reopened, name, [1, 0])
        repeated = revoke.apply_notice(reopened, name, notice)
        check = audit.verify_reader(reopened, name)
    return dict(delivery=arrival, before=before, receipt=receipt, after=after,
                repeat_equal=repeated == receipt, check=check)
