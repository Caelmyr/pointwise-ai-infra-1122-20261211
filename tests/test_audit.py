import unittest

from keystill import audit, dispatch, revoke
from keystill.audit import cargo, licensing
from keystill.vault import Invalid, MemoryVault
from support import point, pool, sample


class TestAudit(unittest.TestCase):
    def test_distinguishes_producer_and_reader_proofs(self):
        producer = sample(mode='portable')
        recipient = MemoryVault()
        package = dispatch.export(producer, 'objects')
        dispatch.load_package(recipient, 'objects', package)
        original = audit.verify_delivery(producer, 'objects')
        isolated = audit.verify_delivery(recipient, 'objects')
        self.assertTrue(original['matches_origin'])
        self.assertIsNone(isolated['matches_origin'])
        self.assertTrue(isolated['verified'])
        self.assertEqual(original['seal'], isolated['seal'])

    def test_reports_changed_source_basis_separately_from_seal(self):
        producer = sample(mode='portable')
        recipient = pool([('local', [point('unrelated', 'blue', 0, 3)])])
        package = dispatch.export(producer, 'objects')
        dispatch.load_package(recipient, 'objects', package)
        proof = audit.verify_reader(recipient, 'objects')
        self.assertTrue(proof['delivery']['verified'])
        self.assertFalse(proof['delivery']['matches_origin'])
        self.assertFalse(proof['intact'])
        with self.assertRaisesRegex(Invalid, 'different frozen origin'):
            licensing.compare_origin(recipient, 'objects')

    def test_origin_report_keeps_transfer_rights_separate(self):
        shared = point('bridge', 'red', 0, 0)
        rows = [shared, dict(shared, owner='blue'), dict(shared, owner='guest'), point('guest', 'guest', 0, 5)]
        producer = pool([('one', rows)])
        dispatch.issue(producer, 'objects', 'portable')
        facts = licensing.compare_origin(producer, 'objects')
        self.assertTrue(facts['inspectable'])
        self.assertEqual((facts['missing'], facts['unexpected'], facts['mismatched']), ([], [], []))
        rights = licensing.license_profile(producer, 'objects')
        self.assertEqual(rights['by_sources'], {'2': 1})
        self.assertEqual(rights['by_owner'], {'red': 1, 'blue': 1})

    def test_index_pages_are_stable_after_local_withdrawal(self):
        vault = sample(mode='portable')
        first = licensing.witness_page(vault, 'objects', limit=1)
        tail = licensing.witness_page(vault, 'objects', offset=first['next'], limit=1)
        self.assertEqual([first['rows'][0]['key'], tail['rows'][0]['key']], ['a', 'b'])
        self.assertIsNone(tail['next'])
        revoke.withdraw(vault, 'objects', 'red', 'lost')
        self.assertEqual(licensing.witness_page(vault, 'objects', limit=1), first)
        self.assertEqual(cargo.receive_limits(vault, 'objects')['held'], 1)

    def test_comparison_distinguishes_mode_and_read_head(self):
        vault = sample(name='first', mode='portable')
        sample(name='second', vault=vault, mode='portable')
        before = cargo.compare(vault, 'first', 'second')
        self.assertTrue(before['same_output'])
        self.assertFalse(before['same_archived_material'])
        revoke.withdraw(vault, 'second', 'red', 'off')
        after = cargo.compare(vault, 'first', 'second')
        self.assertFalse(after['same_current_mass'])
        self.assertFalse(after['same_output'])
        self.assertEqual([row['mass'] for row in after['readers']], ['2/1', '1/1'])

    def test_local_auditor_detects_receipt_content_change(self):
        vault = sample(mode='portable')
        revoke.withdraw(vault, 'objects', 'red', 'removed')
        with vault.edit('readers', 'objects') as record:
            record['transactions']['removed']['after'] = ['a']
        fact = audit.verify_reader(vault, 'objects')
        self.assertFalse(fact['intact'])
        self.assertTrue(fact['delivery']['verified'])
        self.assertIn('removed', fact['continuity']['invalid'])

    def test_terminal_package_never_gets_witness_index(self):
        vault = sample(mode='final')
        self.assertFalse(licensing.license_profile(vault, 'objects')['attributed'])
        self.assertFalse(licensing.compare_origin(vault, 'objects')['inspectable'])
        with self.assertRaisesRegex(Invalid, 'no witness index'):
            licensing.witness_page(vault, 'objects')
        self.assertEqual(cargo.receive_limits(vault, 'objects')['available'], 3)

    def test_dispatch_identity_check_distinguishes_wrong_shipment_from_local_change(self):
        vault = sample(name='from', mode='portable')
        sample(name='to', vault=vault, mode='portable')
        archive = dispatch.export(vault, 'to')
        twins = cargo.comparable_dispatch(vault, 'from', 'to')
        self.assertTrue(twins['same_basis'])
        self.assertNotEqual(twins['first'], twins['second'])
        self.assertEqual(twins['differences'], [])
        self.assertFalse(cargo.inspect_receiver(vault, 'to', twins['first'])['same_delivery'])
        revoke.withdraw(vault, 'to', 'red', 'local')
        result = cargo.inspect_receiver(vault, 'to', archive['seal'])
        self.assertTrue(result['same_delivery'])
        self.assertTrue(result['changed'])
        self.assertEqual((result['original_count'], result['visible_count'], result['receipts']), (2, 1, 1))
