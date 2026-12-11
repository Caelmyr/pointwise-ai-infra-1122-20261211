import unittest
from tempfile import TemporaryDirectory

from keystill import dispatch, lookup, revoke
from keystill.vault import Invalid, Vault
from support import point, pool, sample


class TestCustody(unittest.TestCase):
    def test_receipts_capture_before_after_and_are_idempotent(self):
        vault = sample(mode='portable')
        archive = dispatch.bundle(vault, 'objects')
        first = revoke.withdraw(vault, 'objects', 'red', 'offboard')
        repeat = revoke.withdraw(vault, 'objects', 'red', 'offboard')
        self.assertEqual(first, repeat)
        self.assertEqual((first['before'], first['after'], first['retired'], first['serial']),
                         (['a', 'b'], ['b'], ['red'], 1))
        with self.assertRaisesRegex(Invalid, 'different owner'):
            revoke.withdraw(vault, 'objects', 'blue', 'offboard')
        self.assertEqual(dispatch.bundle(vault, 'objects'), archive)
        self.assertEqual(revoke.history(vault, 'objects'), [first])

    def test_second_id_for_same_source_is_new_receipt_without_change(self):
        vault = sample(mode='portable')
        first = revoke.withdraw(vault, 'objects', 'red', 'offboard')
        second = revoke.withdraw(vault, 'objects', 'red', 'checked')
        self.assertEqual(second['before'], second['after'])
        self.assertEqual(second['after'], first['after'])
        self.assertTrue(second['already'])
        self.assertEqual(second['serial'], 2)
        self.assertNotEqual(first['receipt'], second['receipt'])
        self.assertTrue(revoke.chain(vault, 'objects')['intact'])

    def test_final_refuses_local_change_without_mutating_history(self):
        vault = sample(mode='final')
        final = lookup.current(vault, 'objects')
        with self.assertRaisesRegex(Invalid, 'not independently revisable'):
            revoke.withdraw(vault, 'objects', 'red', 'locked')
        self.assertEqual(lookup.current(vault, 'objects'), final)
        self.assertEqual(revoke.history(vault, 'objects'), [])
        self.assertEqual(revoke.pending(vault, 'objects')['owners'], [])

    def test_wrong_seal_and_unknown_source_do_not_change_head(self):
        vault = sample(mode='portable')
        pack = dispatch.bundle(vault, 'objects')
        notice = dict(seal='wrong', owner='red', operation='dismiss')
        with self.assertRaisesRegex(Invalid, 'different package'):
            revoke.apply_notice(vault, 'objects', notice)
        with self.assertRaisesRegex(Invalid, 'not part'):
            revoke.apply_notice(vault, 'objects', dict(notice, seal=pack['seal'], owner='guest'))
        self.assertEqual(revoke.history(vault, 'objects'), [])
        self.assertEqual(lookup.current(vault, 'objects')['active'], ['a', 'b'])

    def test_receipt_pagination_tracks_serials_and_continuity(self):
        vault = sample(mode='portable')
        a = revoke.withdraw(vault, 'objects', 'red', 'z')
        b = revoke.withdraw(vault, 'objects', 'blue', 'a')
        front = revoke.fetch_range(vault, 'objects', count=1)
        tail = revoke.fetch_range(vault, 'objects', start=front['next'], count=1)
        self.assertEqual((front['events'], tail['events'], tail['next']), ([a], [b], None))
        self.assertTrue(revoke.check(vault, 'objects', 'z')['fingerprint_matches'])
        self.assertTrue(revoke.chain(vault, 'objects')['intact'])

    def test_persistent_reopen_and_final_retry_after_another_notice(self):
        with TemporaryDirectory() as directory:
            file_store = Vault(directory)
            producer = sample(mode='portable')
            wire = dispatch.export(producer, 'objects')
            dispatch.load_package(file_store, 'objects', wire)
            a = revoke.withdraw(file_store, 'objects', 'red', 'first')
            resumed = Vault(directory)
            b = revoke.withdraw(resumed, 'objects', 'blue', 'later')
            self.assertEqual(revoke.withdraw(Vault(directory), 'objects', 'red', 'first'), a)
            self.assertEqual(lookup.current(resumed, 'objects')['status'], 'empty')
            self.assertEqual(revoke.history(resumed, 'objects'), [a, b])
            self.assertEqual(dispatch.bundle(resumed, 'objects'), wire)
            self.assertEqual(resumed.names('pools'), [])

    def test_source_report_separates_original_evidence_and_served_keys(self):
        vault = pool([('one', [point('z', 'red', 0, 7), point('a', 'blue', 0, 0)])])
        dispatch.issue(vault, 'objects', 'portable')
        self.assertEqual(revoke.view(vault, 'objects', 'red')['live_keys'], ['z'])
        revoke.withdraw(vault, 'objects', 'red', 'status')
        stopped = revoke.view(vault, 'objects', 'red')
        self.assertEqual((stopped['keys'], stopped['live_keys'], stopped['first_notice']), (['z'], [], 1))
        self.assertTrue(stopped['retired'])

    def test_shift_review_respects_interval_and_preserves_old_notices(self):
        from keystill.revoke.lineage import review_interval, timeline

        vault = sample(mode='portable')
        original = revoke.withdraw(vault, 'objects', 'red', 'a')
        another = revoke.withdraw(vault, 'objects', 'red', 'b')
        revoke.withdraw(vault, 'objects', 'blue', 'c')
        report = review_interval(vault, 'objects', after=1, through=2)
        self.assertEqual(report['owners'], {'red': dict(commits=1, repeated_with_new_id=1)})
        self.assertEqual(report['removed'], [])
        self.assertEqual(report['last'], another['receipt'])
        self.assertEqual(timeline(vault, 'objects', 'red')['events'], [original, another])

    def test_withdrawing_one_licence_keeps_candidates_licensed_by_another_owner(self):
        shared = point('shared-key', 'red', 0, 5)
        vault = pool([('one', [shared, dict(shared, owner='blue'),
                               point('blue-only', 'blue', 1, 8)])])
        dispatch.issue(vault, 'objects', 'portable')
        receipt = revoke.withdraw(vault, 'objects', 'red', 'offboard-red')
        self.assertEqual(receipt['after'], ['blue-only', 'shared-key'])
        head = lookup.current(vault, 'objects')
        self.assertEqual(head['active'], ['blue-only', 'shared-key'])
        # Remaining weighted mean: (5 + 2*8) / 3 = 7
        self.assertEqual((head['status'], head['vector']), ('ready', ['7/1']))
        self.assertEqual(lookup.one(vault, 'objects', 'shared-key')['witnesses'], ['blue'])
        second = revoke.withdraw(vault, 'objects', 'blue', 'offboard-blue')
        self.assertEqual(second['after'], [])
        self.assertEqual(lookup.current(vault, 'objects')['status'], 'empty')
        self.assertTrue(revoke.chain(vault, 'objects')['intact'])
