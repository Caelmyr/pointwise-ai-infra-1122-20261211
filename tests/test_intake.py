import unittest

from keystill import intake
from keystill.vault import Invalid
from support import point, pool


class TestIntake(unittest.TestCase):
    def test_attest_twice_share_one_candidate(self):
        vault = pool([('first', [point('x', 'red', -2, 11)]),
                      ('second', [point('x', 'blue', -2, 11)])])
        stats = intake.inspect(vault, 'objects')
        found = intake.find(vault, 'objects', 'x')
        self.assertEqual((stats['distinct'], stats['attestations']), (1, 2))
        self.assertEqual(found['candidate']['vector'], [11])
        self.assertEqual([(row['owner'], row['first_piece']) for row in found['evidence']],
                         [('blue', 'second'), ('red', 'first')])

    def test_conflict_rolls_back_the_whole_piece(self):
        first = point('z', 'red', 0, 7)
        vault = pool([('one', [first])], freeze=False)
        with self.assertRaisesRegex(Invalid, 'conflicting payload'):
            intake.ingest(vault, 'objects', 'two', [point('a', 'blue', 0, 0), point('z', 'blue', 0, 8)])
        self.assertEqual(intake.inspect(vault, 'objects')['pieces'], 1)
        self.assertEqual(intake.catalogue(vault, 'objects')['entries'],
                         [dict(key='z', score=0, vector=[7], witnesses=['red'])])
        self.assertEqual(intake.ingest(vault, 'objects', 'two', [point('a', 'blue', 0, 0)])['admitted'], 1)

    def test_retry_respects_normalized_piece_and_original_receipt(self):
        a = point('a', 'red', 0, 7)
        b = point('b', 'blue', 2, 0)
        vault = pool(freeze=False)
        first = intake.ingest(vault, 'objects', 'one', [a, b])
        second = intake.ingest(vault, 'objects', 'one', [b, a, None, a])
        self.assertEqual(dict(first, repeated=True), second)
        with self.assertRaisesRegex(Invalid, 'piece identifier reused'):
            intake.ingest(vault, 'objects', 'one', [a])
        self.assertEqual(intake.inspect(vault, 'objects')['attestations'], 2)

    def test_freeze_refuses_new_witness_even_for_known_key(self):
        a = point('a', 'red', 0, 7)
        vault = pool([('one', [a])])
        original = intake.freeze(vault, 'objects')
        self.assertEqual(intake.ingest(vault, 'objects', 'old', [a])['admitted'], 0)
        with self.assertRaisesRegex(Invalid, 'frozen'):
            intake.ingest(vault, 'objects', 'late', [dict(a, owner='blue')])
        self.assertEqual(intake.freeze(vault, 'objects'), original)
        self.assertEqual(intake.inspect(vault, 'objects')['pieces'], 1)

    def test_padding_ignores_null_but_checks_invalid_non_null_rows(self):
        vault = pool(freeze=False)
        result = intake.ingest(vault, 'objects', 'short-tail', [None, point('a', 'red', 0, 4), None])
        self.assertEqual((result['claims'], result['admitted']), (1, 1))
        with self.assertRaisesRegex(Invalid, 'score'):
            intake.ingest(vault, 'objects', 'bad', [None, point('b', 'red', True, 5)])
        report = intake.inspect(vault, 'objects')
        self.assertEqual((report['pieces'], report['distinct'], report['attestations']), (1, 1, 1))

    def test_frozen_basis_independent_of_claim_arrival_and_physical_piece(self):
        a = point('a', 'red', -1, 2)
        b = point('a', 'blue', -1, 2)
        c = point('b', 'blue', 3, 90)
        whole = pool([('all', [a, b, c])])
        split = pool([('tail', [c]), ('detail', [b, a]), ('retry', [b])])
        result = intake.verify(split, 'objects')
        self.assertTrue(result['intact'])
        self.assertEqual(result['recorded'], intake.verify(whole, 'objects')['recorded'])

    def test_inventory_keeps_real_last_key_and_rejects_bad_width(self):
        rows = [point(key, 'blue', 0, -3, 3) for key in ['f', 'd', 'h']]
        vault = pool([('records', rows)], width=2, freeze=False)
        front = intake.catalogue(vault, 'objects', limit=2)
        tail = intake.catalogue(vault, 'objects', after=front['after'], limit=2)
        self.assertEqual([line['key'] for line in front['entries']], ['d', 'f'])
        self.assertEqual([line['key'] for line in tail['entries']], ['h'])
        self.assertIsNone(tail['after'])
        with self.assertRaisesRegex(Invalid, 'wrong width'):
            intake.ingest(vault, 'objects', 'bad', [point('i', 'blue', 0, 5)])

    def test_piece_listing_tracks_only_admissions_and_original_receipts(self):
        from keystill.intake.evidence import piece_rows

        a = point('a', 'red', 1, 7)
        vault = pool([('one', [a]), ('two', [a, dict(a, owner='blue')]), ('zero', [])])
        front = piece_rows(vault, 'objects', start=0, limit=2)
        tail = piece_rows(vault, 'objects', start=front['next'], limit=2)
        self.assertEqual(front['stored'], 3)
        self.assertEqual(front['pieces'][0]['owners'], {'red': 1})
        self.assertEqual(front['pieces'][1]['owners'], {'blue': 1})
        self.assertEqual(front['pieces'][1]['receipt']['claims'], 2)
        self.assertIsNone(tail['pieces'][0]['first_key'])
        self.assertIsNone(tail['next'])
