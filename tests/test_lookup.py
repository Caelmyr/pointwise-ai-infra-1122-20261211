import unittest

from keystill import dispatch, lookup, revoke
from keystill.vault import Invalid
from support import point, pool, sample


class TestLookup(unittest.TestCase):
    def test_signed_multidimensional_score_matches_exact_hand_calculation(self):
        rows = [point('long', 'red', 0, 3, -4), point('short', 'blue', 1, 0, 1)]
        vault = pool([('one', rows)], width=2)
        dispatch.issue(vault, 'objects', 'final')
        preview = lookup.current(vault, 'objects')
        scored = lookup.score(vault, 'objects', [-4, -3])
        self.assertEqual(preview['vector'], ['1/1', '-2/3'])
        self.assertEqual(scored['score'], '-2/1')
        self.assertEqual(scored['direction'], [-4, -3])
        self.assertEqual(preview['seal'], scored['seal'])

    def test_ranking_is_stable_under_ties_and_repeated_requests(self):
        vault = sample(mode='final')
        items = [dict(name='c', direction=[-1]), dict(name='b', direction=[1]),
                 dict(name='a', direction=[1]), dict(name='a', direction=[1])]
        hits = lookup.rank(vault, 'objects', items, 2)
        self.assertEqual(hits['requested'], 3)
        self.assertEqual(hits['hits'], [dict(target='a', score='3/1'), dict(target='b', score='3/1')])
        self.assertEqual(lookup.rank(vault, 'objects', list(reversed(items)), 2), hits)

    def test_threshold_rational_equality_and_negative_score(self):
        vault = sample(mode='portable')
        items = [dict(name='neg', direction=[-1]), dict(name='unit', direction=[1])]
        self.assertEqual(lookup.threshold(vault, 'objects', items, '2/2')['hits'],
                         [dict(target='unit', score='1/1')])
        self.assertEqual(lookup.threshold(vault, 'objects', items, '-1')['hits'],
                         [dict(target='neg', score='-1/1'), dict(target='unit', score='1/1')])
        with self.assertRaisesRegex(Invalid, 'valid rational'):
            lookup.threshold(vault, 'objects', items, '3/0')

    def test_rejects_conflicting_target_and_inexact_direction(self):
        vault = sample(mode='portable')
        with self.assertRaisesRegex(Invalid, 'inconsistent directions'):
            lookup.rank(vault, 'objects', [dict(name='tag', direction=[0]), dict(name='tag', direction=[1])])
        with self.assertRaisesRegex(Invalid, 'must be an integer'):
            lookup.score(vault, 'objects', [True])
        with self.assertRaisesRegex(Invalid, 'wrong width'):
            lookup.score(vault, 'objects', [1, 2])
        self.assertEqual(lookup.score(vault, 'objects', [1])['score'], '1/1')

    def test_empty_reader_has_no_false_zero_match(self):
        vault = pool([('only', [point('c', 'red', 0, 4)])])
        dispatch.issue(vault, 'objects', 'portable')
        revoke.withdraw(vault, 'objects', 'red', 'last')
        result = lookup.score(vault, 'objects', [1])
        self.assertIsNone(result['score'])
        self.assertEqual(result['status'], 'empty')
        self.assertEqual(lookup.rank(vault, 'objects', [dict(name='x', direction=[1])])['hits'], [])
        self.assertIsNone(lookup.current(vault, 'objects')['vector'])

    def test_evidence_pagination_returns_only_live_rows(self):
        vault = sample(mode='portable')
        start = lookup.parcel(vault, 'objects', limit=1)
        self.assertEqual(lookup.one(vault, 'objects', 'a')['witnesses'], ['red'])
        revoke.withdraw(vault, 'objects', 'red', 'retire')
        tail = lookup.parcel(vault, 'objects', after='a', limit=1)
        self.assertEqual(lookup.one(vault, 'objects', 'a')['state'], 'withdrawn')
        self.assertEqual(lookup.one(vault, 'objects', 'c')['state'], 'unknown')
        self.assertNotEqual(start, tail)
        self.assertEqual(lookup.current(vault, 'objects')['active'], ['b'])

    def test_same_projection_after_zero_coordinate_uses_signed_exact_wire(self):
        rows = [point('a', 'red', 0, 12, 6), point('b', 'blue', 0, 0, 0)]
        vault = pool([('mixed', rows)], width=2)
        dispatch.issue(vault, 'objects', 'portable')
        self.assertEqual(lookup.score(vault, 'objects', [1, -2])['score'], '0/1')
        revoke.withdraw(vault, 'objects', 'red', 'off')
        self.assertEqual(lookup.score(vault, 'objects', [1, -2])['score'], '0/1')
        limit = lookup.limits(vault, 'objects')
        self.assertEqual((limit['minimum'], limit['maximum'], limit['spread']), ('0/1', '0/1', '0/1'))

    def test_margin_decomposes_actual_signed_component_differences(self):
        from keystill.lookup.rank import compare_targets

        vault = pool([('whole', [point('row', 'red', 2, 4, -3)])], width=2)
        dispatch.issue(vault, 'objects', 'portable')
        facts = compare_targets(vault, 'objects', [2, 1], [1, 3])
        self.assertEqual((facts['first'], facts['second'], facts['margin']), ('5/1', '-5/1', '10/1'))
        self.assertEqual(facts['coordinates'], [dict(index=0, margin='4/1'), dict(index=1, margin='6/1')])
        revoke.withdraw(vault, 'objects', 'red', 'empty')
        empty = compare_targets(vault, 'objects', [2, 1], [1, 3])
        self.assertEqual((empty['margin'], empty['coordinates'], empty['status']), (None, [], 'empty'))
