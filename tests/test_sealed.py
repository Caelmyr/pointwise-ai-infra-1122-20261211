import unittest
from tempfile import TemporaryDirectory

from keystill import audit, dispatch, intake, lookup, replays, revoke
from keystill.vault import Invalid, MemoryVault, Vault, fingerprint
from support import point, pool

OWNERS = {'local-a': 'portable', 'local-b': 'portable', 'partner': 'terminal'}


def sealed_pool(vault=None, *, name='session'):
    vault = vault or MemoryVault()
    rows = [point('la', 'local-a', 0, 2), point('lb', 'local-b', 0, 6),
            point('tp', 'partner', 1, 10)]
    pool([('session-piece', rows)], vault=vault, name=name, width=1, owners=OWNERS)
    return vault


class TestSealedCommitment(unittest.TestCase):
    def test_bare_issue_is_the_sealed_joint_commitment(self):
        vault = sealed_pool()
        package = dispatch.issue(vault, 'session')
        self.assertEqual(package['mode'], 'sealed')
        self.assertEqual(package['count'], 3)
        self.assertEqual(package['vector'], ['7/1'])
        self.assertEqual(package['mass'], 262144)
        # Terminal material contributes to the joint vector but never ships as
        # independently re-computable entries.
        self.assertEqual(sorted(package['entries']), ['la', 'lb'])
        self.assertEqual(package['support'], {'la': ['local-a'], 'lb': ['local-b']})
        self.assertNotIn('tp', package['entries'])

    def test_sealed_head_serves_the_joint_vector_until_the_first_revocation(self):
        vault = sealed_pool()
        dispatch.issue(vault, 'session')
        head = lookup.current(vault, 'session')
        self.assertEqual((head['status'], head['vector'], head['count']), ('ready', ['7/1'], 3))
        self.assertEqual(head['active'], ['la', 'lb'])
        self.assertEqual(lookup.score(vault, 'session', [1])['score'], '7/1')

    def test_portable_withdrawal_is_settled_without_the_origin_pool(self):
        producer = sealed_pool()
        dispatch.issue(producer, 'session')
        wire = dispatch.export(producer, 'session')
        receiver = MemoryVault()
        dispatch.load_package(receiver, 'session', wire)
        self.assertEqual(lookup.score(receiver, 'session', [1])['score'], '7/1')
        receipt = revoke.apply_notice(
            receiver, 'session', dict(seal=wire['seal'], owner='local-a', operation='pull-a'))
        self.assertEqual((receipt['before'], receipt['after'], receipt['retired']),
                         (['la', 'lb'], ['lb'], ['local-a']))
        head = lookup.current(receiver, 'session')
        self.assertEqual((head['vector'], head['mass'], head['count']), (['6/1'], '1/1', 1))
        self.assertEqual(lookup.score(receiver, 'session', [1])['score'], '6/1')
        self.assertEqual(lookup.one(receiver, 'session', 'la')['state'], 'withdrawn')
        self.assertEqual(lookup.one(receiver, 'session', 'lb')['witnesses'], ['local-b'])
        self.assertTrue(audit.verify_reader(receiver, 'session')['intact'])

    def test_terminal_licence_cannot_be_withdrawn_or_recomputed_offline(self):
        vault = sealed_pool()
        package = dispatch.issue(vault, 'session')
        with self.assertRaisesRegex(Invalid, 'not part'):
            revoke.apply_notice(
                vault, 'session', dict(seal=package['seal'], owner='partner', operation='x'))
        self.assertEqual(revoke.pending(vault, 'session')['owners'],
                         [dict(owner='local-a', served=1, archived=0),
                          dict(owner='local-b', served=1, archived=0)])

    def test_a_session_cannot_switch_promises_after_publication(self):
        vault = sealed_pool()
        sealed = dispatch.issue(vault, 'session')
        for mode in ('final', 'portable'):
            with self.assertRaisesRegex(Invalid, 'different published package'):
                dispatch.issue(vault, 'session', mode)
        self.assertEqual(dispatch.issue(vault, 'session'), sealed)
        self.assertEqual(dispatch.bundle(vault, 'session')['mode'], 'sealed')

    def test_explicit_modes_keep_their_original_profiles(self):
        final_vault = MemoryVault()
        sealed_pool(final_vault, name='final-pool')
        final = dispatch.issue(final_vault, 'final-pool', 'final')
        self.assertEqual((final['mode'], final['count'], 'entries' in final), ('final', 3, False))
        portable_vault = MemoryVault()
        sealed_pool(portable_vault, name='portable-pool')
        portable = dispatch.issue(portable_vault, 'portable-pool', 'portable')
        self.assertEqual((portable['mode'], sorted(portable['entries']), portable['vector']),
                         ('portable', ['la', 'lb'], ['4/1']))

    def test_detached_sealed_package_validates_and_keeps_its_archive(self):
        producer = sealed_pool()
        dispatch.issue(producer, 'session')
        wire = dispatch.export(producer, 'session')
        self.assertEqual(dispatch.validate(dict(wire))['seal'], wire['seal'])
        receiver = MemoryVault()
        loaded = dispatch.load_package(receiver, 'session', wire)
        self.assertEqual((loaded['mode'], loaded['active'], loaded['transactions']), ('sealed', 2, 0))
        self.assertIn('portable_fingerprint', wire)

        def reseal(tampered):
            tampered['seal'] = fingerprint(dispatch.proof_content(tampered))
            return tampered

        from copy import deepcopy
        tampered_vector = reseal(dict(deepcopy(wire), vector=['8/1']))
        with self.assertRaisesRegex(Invalid, 'sealed vector'):
            dispatch.load_package(MemoryVault(), 'session', tampered_vector)
        tampered_entry = deepcopy(wire)
        tampered_entry['entries']['la']['vector'] = [99]
        with self.assertRaisesRegex(Invalid, 'fingerprint'):
            dispatch.load_package(MemoryVault(), 'session', reseal(tampered_entry))
        tampered_support = deepcopy(wire)
        tampered_support['support']['la'] = ['local-a', 'local-b']
        with self.assertRaisesRegex(Invalid, 'fingerprint'):
            dispatch.load_package(MemoryVault(), 'session', reseal(tampered_support))
        tampered_fingerprint = reseal(dict(deepcopy(wire), portable_fingerprint='f' * 64))
        with self.assertRaisesRegex(Invalid, 'fingerprint'):
            dispatch.load_package(MemoryVault(), 'session', tampered_fingerprint)

    def test_handoff_demo_is_redoable_and_documents_the_receiver_cost(self):
        output = replays.handoff(MemoryVault(), 'session')
        self.assertEqual(output['mode'], 'sealed')
        self.assertEqual((output['initial_score'], output['revised_score']), ('7/1', '6/1'))
        self.assertEqual((output['joint_count'], output['portable_keys']), (3, ['la', 'lb']))
        self.assertEqual(output['receipt']['after'], ['lb'])
        self.assertTrue(output['repeat_equal'])
        self.assertEqual(output['withdrawn_evidence'], 'withdrawn')
        self.assertTrue(output['check']['intact'])
        # Running it again on a fresh vault reproduces every committed number.
        self.assertEqual(replays.handoff(MemoryVault(), 'session'), output)


class TestPortableRevocation(unittest.TestCase):
    def build(self, extra_licence):
        owners = {'h1': 'portable', 'h2': 'portable'}
        vault = MemoryVault()
        batch = [point('a', 'h1', 0, 4), point('b', 'h2', 0, 6)]
        if extra_licence:
            batch.append(dict(point('a', 'h1', 0, 4), owner='h2'))
        pool([('only-piece', batch)], vault=vault, width=1, owners=owners)
        dispatch.issue(vault, 'objects', 'portable')
        return vault, dispatch.export(vault, 'objects')

    def test_exclusive_single_piece_query_follows_each_revocation_to_empty(self):
        vault, wire = self.build(False)
        receiver = MemoryVault()
        dispatch.load_package(receiver, 'objects', wire)
        self.assertEqual(lookup.score(receiver, 'objects', [1])['score'], '5/1')
        first = revoke.apply_notice(receiver, 'objects',
                                    dict(seal=wire['seal'], owner='h1', operation='n1'))
        self.assertEqual(first['after'], ['b'])
        self.assertEqual(lookup.score(receiver, 'objects', [1])['score'], '6/1')
        revoke.apply_notice(receiver, 'objects', dict(seal=wire['seal'], owner='h2', operation='n2'))
        self.assertEqual(lookup.score(receiver, 'objects', [1])['status'], 'empty')
        self.assertIsNone(lookup.current(receiver, 'objects')['vector'])

    def test_shared_licence_keeps_material_that_the_other_owner_still_authorises(self):
        vault, wire = self.build(True)
        receiver = MemoryVault()
        dispatch.load_package(receiver, 'objects', wire)
        revoke.apply_notice(receiver, 'objects', dict(seal=wire['seal'], owner='h1', operation='drop-1'))
        evidence = lookup.one(receiver, 'objects', 'a')
        self.assertEqual((evidence['state'], evidence['witnesses']), ('available', ['h2']))
        self.assertEqual(lookup.score(receiver, 'objects', [1])['score'], '5/1')

    def test_two_packages_with_equal_pooling_diverge_after_revocation(self):
        _, with_licence = self.build(True)
        _, without_licence = self.build(False)
        self.assertEqual(with_licence['vector'], without_licence['vector'])
        reader_with, reader_without = MemoryVault(), MemoryVault()
        dispatch.load_package(reader_with, 'objects', with_licence)
        dispatch.load_package(reader_without, 'objects', without_licence)
        revoke.apply_notice(reader_with, 'objects',
                            dict(seal=with_licence['seal'], owner='h1', operation='drop-1'))
        revoke.apply_notice(reader_without, 'objects',
                            dict(seal=without_licence['seal'], owner='h1', operation='drop-1'))
        self.assertEqual(lookup.one(reader_with, 'objects', 'a')['state'], 'available')
        self.assertEqual(lookup.one(reader_without, 'objects', 'a')['state'], 'withdrawn')
        self.assertEqual([row['key'] for row in lookup.parcel(reader_with, 'objects')['rows']], ['a', 'b'])
        self.assertEqual([row['key'] for row in lookup.parcel(reader_without, 'objects')['rows']], ['b'])
        for reader, package in ((reader_with, with_licence), (reader_without, without_licence)):
            revoke.apply_notice(reader, 'objects',
                                dict(seal=package['seal'], owner='h2', operation='drop-2'))
            self.assertEqual(lookup.score(reader, 'objects', [1])['status'], 'empty')

    def test_reopen_reload_and_resubmit_preserve_archive_receipts_and_head(self):
        _, wire = self.build(False)
        with TemporaryDirectory() as directory:
            desk = Vault(directory)
            dispatch.load_package(desk, 'objects', wire)
            first = revoke.apply_notice(desk, 'objects',
                                        dict(seal=wire['seal'], owner='h1', operation='n1'))
            reopened = Vault(directory)
            reload = dispatch.load_package(reopened, 'objects', wire)
            self.assertEqual((reload['active'], reload['transactions']), (1, 1))
            resent = revoke.apply_notice(reopened, 'objects',
                                         dict(seal=wire['seal'], owner='h1', operation='n1'))
            self.assertEqual(resent, first)
            self.assertEqual(dispatch.bundle(reopened, 'objects'), wire)
            self.assertEqual(lookup.current(reopened, 'objects')['active'], ['b'])
            self.assertEqual(revoke.history(reopened, 'objects'), [first])
            self.assertTrue(audit.verify_reader(reopened, 'objects')['intact'])


class TestReshardedHandoff(unittest.TestCase):
    def test_issued_package_is_identical_when_upstream_shards_change(self):
        result = replays.fanout(MemoryVault(), 'fan', seed=19, size=19)
        self.assertTrue(result['matching_basis'])
        self.assertTrue(result['matching_vector'])
        self.assertTrue(result['matching_package'])
        self.assertEqual(result['package_seal'], result['sharded_seal'])
