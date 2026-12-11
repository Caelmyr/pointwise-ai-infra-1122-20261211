import unittest
from copy import deepcopy

from keystill import dispatch, lookup, revoke
from keystill.vault import Invalid, MemoryVault, fingerprint
from support import point, pool, sample


class TestHandoff(unittest.TestCase):
    def test_explicit_final_is_aggregate_only(self):
        vault = sample()
        package = dispatch.issue(vault, 'objects', 'final')
        self.assertEqual(package['vector'], ['3/1'])
        self.assertEqual(package['count'], 3)
        self.assertNotIn('entries', package)
        self.assertNotIn('support', package)
        self.assertTrue(dispatch.compatibility(vault, 'objects', 'fixed')['readable'])
        self.assertFalse(dispatch.compatibility(vault, 'objects', 'revisable')['readable'])

    def test_portable_retains_licensed_witness_only(self):
        x = point('owned-in-both', 'red', 0, 6)
        rows = [x, dict(x, owner='guest'), point('only-guest', 'guest', 0, 8)]
        vault = pool([('one', rows)])
        details = dispatch.eligibility(vault, 'objects')
        self.assertEqual(details['material_excluded'], ['only-guest'])
        self.assertEqual(details['portable_owners'], ['red'])
        package = dispatch.issue(vault, 'objects', 'portable')
        self.assertEqual(package['support'], {'owned-in-both': ['red']})
        self.assertEqual(package['count'], 1)
        self.assertEqual(package['vector'], ['6/1'])

    def test_no_eligible_package_never_creates_reader(self):
        vault = pool([('guest', [point('c', 'guest', 0, 1)])])
        with self.assertRaisesRegex(Invalid, 'eligible material'):
            dispatch.issue(vault, 'objects', 'portable')
        self.assertEqual(vault.names('readers'), [])
        self.assertEqual(dispatch.issue(vault, 'objects', 'final')['count'], 1)

    def test_alternate_profile_does_not_replace_record(self):
        vault = sample(mode='portable')
        original = dispatch.bundle(vault, 'objects')
        with self.assertRaisesRegex(Invalid, 'different published package'):
            dispatch.issue(vault, 'objects', 'final')
        self.assertEqual(dispatch.issue(vault, 'objects', 'portable'), original)
        self.assertEqual(dispatch.inventory(vault), {'packages': [dict(pool='objects', mode='portable',
                                                                      seal=original['seal'], count=2)]})

    def test_import_rejects_changed_payload_and_mixed_pool(self):
        vault = sample(mode='portable')
        receiver = MemoryVault()
        bundle = dispatch.export(vault, 'objects')
        changed = deepcopy(bundle)
        changed['entries']['a']['vector'] = [99]
        with self.assertRaisesRegex(Invalid, 'seal'):
            dispatch.load_package(receiver, 'objects', changed)
        with self.assertRaisesRegex(Invalid, 'belongs to another'):
            dispatch.load_package(receiver, 'other', bundle)
        self.assertEqual(receiver.names('readers'), [])
        self.assertEqual(dispatch.load_package(receiver, 'objects', bundle)['seal'], bundle['seal'])

    def test_sealed_transport_requires_consistent_witness_index(self):
        vault = sample(mode='portable')
        package = dispatch.export(vault, 'objects')
        package['support']['a'] = ['red', 'red']
        package['seal'] = fingerprint(dispatch.proof_content(package))
        with self.assertRaisesRegex(Invalid, 'duplicate owner support'):
            dispatch.validate(package)
        del package['support']['a']
        package['seal'] = fingerprint(dispatch.proof_content(package))
        with self.assertRaisesRegex(Invalid, 'keys and source support'):
            dispatch.validate(package)

    def test_reimport_does_not_reset_reader(self):
        producer = sample(mode='portable')
        receiver = MemoryVault()
        wire = dispatch.export(producer, 'objects')
        dispatch.load_package(receiver, 'objects', wire)
        receipt = revoke.withdraw(receiver, 'objects', 'red', 'delisted')
        again = dispatch.load_package(receiver, 'objects', wire)
        self.assertEqual(again['transactions'], 1)
        self.assertEqual(again['active'], 1)
        self.assertEqual(revoke.history(receiver, 'objects'), [receipt])
        self.assertEqual(lookup.current(receiver, 'objects')['active'], ['b'])
        self.assertEqual(lookup.current(producer, 'objects')['active'], ['a', 'b'])

    def test_shipping_list_has_stable_identity_and_real_bytes(self):
        from keystill.dispatch.compatibility import shipping_list
        from keystill.vault import canonical

        vault = sample(name='old', mode='final')
        sample(name='new', vault=vault, mode='portable')
        manifest = shipping_list(vault, ['old', 'new', 'new'])
        self.assertEqual(manifest, shipping_list(vault, ['new', 'old']))
        self.assertEqual(manifest['modes'], {'portable': 1, 'final': 1})
        self.assertEqual([entry['pool'] for entry in manifest['queue']], ['new', 'old'])
        expected = sum(len(canonical(dispatch.bundle(vault, name)).encode()) for name in ('new', 'old'))
        self.assertEqual(manifest['bytes'], expected)

    def test_resealed_wire_must_keep_exact_attested_totals(self):
        sender = sample(mode='portable')
        recipient = MemoryVault()
        incorrect = dispatch.export(sender, 'objects')
        incorrect['moments'][0] += 1
        incorrect['seal'] = fingerprint(dispatch.proof_content(incorrect))
        with self.assertRaisesRegex(Invalid, 'does not match the witnessed material'):
            dispatch.load_package(recipient, 'objects', incorrect)
        self.assertEqual(recipient.names('readers'), [])
        unit = dispatch.export(sender, 'objects')
        unit['basis'] = 'detached-from-origin'
        unit['seal'] = fingerprint(dispatch.proof_content(unit))
        with self.assertRaisesRegex(Invalid, 'frozen basis identifier'):
            dispatch.load_package(recipient, 'objects', unit)
