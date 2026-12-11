"""Offline workbench commands for a collection and its reader copy."""

import argparse
import json
import sys
from . import audit, dispatch, intake, lookup, replays, revoke, weigh
from .audit import cargo, licensing
from .dispatch.compatibility import shipping_list
from .intake.evidence import piece_rows
from .lookup.rank import compare_targets
from .replays import courier
from .revoke.lineage import review_interval, timeline
from .weigh.diagnosis import compare_pools
from .vault import Invalid, Vault


def actions():
    return {
        'new': (intake.open_pool, ('name', 'width:int', 'owners:json')),
        'add': (intake.ingest, ('name', 'piece', 'batch:json')),
        'freeze': (intake.freeze, ('name',)),
        'pool': (intake.inspect, ('name',)),
        'preview': (weigh.pool_report, ('name',)),
        'issue': (dispatch.issue, ('name', 'mode:optional')),
        'bundle': (dispatch.bundle, ('name',)),
        'read': (lookup.current, ('name',)),
        'score': (lookup.score, ('name', 'direction:json')),
        'withdraw': (revoke.withdraw, ('name', 'owner', 'operation')),
        'history': (revoke.history, ('name',)),
        'export': (dispatch.export, ('name',)),
        'load-package': (dispatch.load_package, ('name', 'package:json')),
        'notice': (revoke.apply_notice, ('name', 'notice:json')),
        'evidence': (lookup.one, ('name', 'key')),
        'rank': (lookup.rank, ('name', 'items:json')),
        'eligibility': (dispatch.eligibility, ('name',)),
        'delivery-check': (audit.verify_delivery, ('name',)),
        'verify-reader': (audit.verify_reader, ('name',)),
        'compare-origin': (licensing.compare_origin, ('name',)),
        'source-profile': (licensing.license_profile, ('name',)),
        'source-history': (timeline, ('name', 'owner')),
        'demo': (replays.demo, ('name',)),
        'handoff': (replays.handoff, ('name',)),
        'rehearse': (replays.rehearse, ('name',)),
        'fanout': (replays.fanout, ('name', 'seed:int', 'size:int')),
        'bench': (replays.bench, ('rounds:int',)),
        'pieces': (piece_rows, ('name', 'start:int', 'limit:int')),
        'compare-pools': (compare_pools, ('name', 'other')),
        'shipping-list': (shipping_list, ('names:json',)),
        'review-interval': (review_interval, ('name', 'after:int', 'through:int')),
        'compare-targets': (compare_targets, ('name', 'first:json', 'second:json')),
        'check-recipient': (cargo.inspect_receiver, ('name', 'seal')),
        'compare-packages': (cargo.comparable_dispatch, ('name', 'other')),
        'courier-drill': (courier.cohort, ('name', 'count:int')),
        'run-notices': (courier.run_notices, ('name', 'changes:json', 'direction:json')),
        'shift-checklist': (courier.operator_review, ('name', 'expected:json')),
    }


def parse_document(raw):
    if raw == '-':
        return json.load(sys.stdin)
    if raw.startswith('@'):
        with open(raw[1:], encoding='utf-8-sig') as document:
            return json.load(document)
    return json.loads(raw)


def main(argv=None):
    registry = actions()
    parser = argparse.ArgumentParser(prog='keystill')
    parser.add_argument('--vault', default='workbench')
    menus = parser.add_subparsers(dest='command', required=True)
    for command, (_, fields) in registry.items():
        action = menus.add_parser(command)
        for field in fields:
            name, _, decoder = field.partition(':')
            if decoder == 'optional':
                action.add_argument(name, nargs='?')
            else:
                action.add_argument(name, type={'int': int, 'json': parse_document, '': str}[decoder])
    listener = menus.add_parser('serve')
    listener.add_argument('--host', default='0.0.0.0')
    listener.add_argument('--port', default=8080, type=int)
    try:
        options = vars(parser.parse_args(argv))
    except (Invalid, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    command = options.pop('command')
    vault = Vault(options.pop('vault'))
    kwargs = {key: value for key, value in options.items() if value is not None}
    try:
        if command == 'serve':
            from .http import serve

            serve(vault, **kwargs)
            return 0
        result = registry[command][0](vault, **kwargs)
    except (Invalid, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
