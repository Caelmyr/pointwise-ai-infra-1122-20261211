import unittest
from fractions import Fraction

from keystill import weigh
from keystill.vault import Invalid
from support import point, pool


class TestWeights(unittest.TestCase):
    def test_preserves_signed_numerator_in_each_projection(self):
        rows = [point('x', 'red', -1, -9, 2), point('y', 'blue', 1, 3, 0)]
        vault = pool([('single', rows)], width=2)
        result = weigh.pool_report(vault, 'objects')
        self.assertEqual(result['mass'], '5/2')
        self.assertEqual(result['moments'], ['3/2', '1/1'])
        self.assertEqual(result['vector'], ['3/5', '2/5'])
        self.assertEqual(result['keys'], ['x', 'y'])

    def test_dyadic_bounds_have_exact_nonzero_mass(self):
        rows = [point('narrow', 'red', -16, -1), point('heavy', 'blue', 16, 1)]
        vault = pool([('single', rows)])
        result = weigh.pool_report(vault, 'objects')
        self.assertEqual(Fraction(result['mass']), Fraction(1 + (1 << 32), 1 << 16))
        self.assertEqual(Fraction(result['vector'][0]), Fraction((1 << 32) - 1, (1 << 32) + 1))
        self.assertEqual(weigh.wire(Fraction(-9, 27)), '-1/3')

    def test_duplicate_claims_do_not_multiply_exact_mass(self):
        a = point('key', 'red', 2, 13)
        vault = pool([('red', [a]), ('blue', [dict(a, owner='blue')]), ('retry', [a])])
        first = weigh.pool_report(vault, 'objects')
        duplicate = weigh.mass_check(vault, 'objects')
        self.assertEqual(first['mass'], '4/1')
        self.assertEqual(first['moments'], ['52/1'])
        self.assertEqual(first['vector'], ['13/1'])
        self.assertEqual(duplicate['repeated_keys'], 1)
        self.assertTrue(duplicate['complete'])

    def test_empty_preview_is_explicit(self):
        vault = pool([('padding', [None, None]), ('empty', [])])
        status = weigh.pool_report(vault, 'objects')
        self.assertEqual(status['keys'], [])
        self.assertEqual(status['mass'], '0/1')
        self.assertEqual(status['moments'], ['0/1'])
        self.assertIsNone(status['vector'])

    def test_preview_needs_a_frozen_basis(self):
        vault = pool([('fresh', [point('x', 'red', 0, 2)])], freeze=False)
        with self.assertRaisesRegex(Invalid, 'freeze'):
            weigh.pool_report(vault, 'objects')
        expected = weigh.scalars([point('x', 'red', 0, 2)], 1)
        self.assertEqual(expected, (65536, [131072]))

    def test_tail_from_one_candidate_keeps_each_coordinate(self):
        identical = [point(key, 'red', score, -2, 3, -5) for key, score in [('a', 2), ('b', -2), ('c', -3)]]
        split = pool([('tail', identical[-1:]), ('body', identical[:2]), ('empty', [])], width=3)
        full = pool([('body', identical)], width=3)
        right = weigh.pool_report(split, 'objects')
        self.assertEqual(right, weigh.pool_report(full, 'objects'))
        self.assertEqual(right['vector'], ['-2/1', '3/1', '-5/1'])
        self.assertEqual(right['mass'], '35/8')

    def test_weighted_zero_is_distinct_from_missing_material(self):
        vault = pool([('found', [point('x', 'red', -4, 0)])])
        outcome = weigh.pool_report(vault, 'objects')
        self.assertEqual(outcome['mass'], '1/16')
        self.assertEqual(outcome['moments'], ['0/1'])
        self.assertEqual(outcome['vector'], ['0/1'])

    def test_comparison_surfaces_same_keys_but_changed_weighted_coordinates(self):
        from keystill.weigh.diagnosis import compare_pools

        a = point('old', 'red', 0, 3)
        b = point('other', 'blue', 2, -1)
        vault = pool([('one', [a, b])], name='first')
        pool([('one', [dict(a, vector=[4]), b])], vault=vault, name='second')
        comparison = compare_pools(vault, 'first', 'second')
        self.assertFalse(comparison['common_basis'])
        self.assertTrue(comparison['same_mass'])
        self.assertFalse(comparison['same_vector'])
        self.assertEqual(comparison['moment_changes'], [dict(index=0, first='-1/1', second='0/1')])
        self.assertEqual((comparison['first_only'], comparison['second_only']), ([], []))

    def test_pooled_vector_is_invariant_under_resharding_order_tails_and_nulls(self):
        # The exact briefing case: weights (2**0, 2**1, 2**0) at coords (0, 6, 0).
        rows = [point('a', 'red', 0, 0), point('b', 'blue', 1, 6), point('c', 'red', 0, 0)]
        whole = pool([('full', rows)])
        split = pool([('tail', rows[-1:]), ('head', rows[:2])])
        shuffled = pool([('one', [rows[2], None, rows[0]]), ('two', [None, rows[1], rows[1]])])
        expected_vector = ['3/1']
        expected_mass = '4/1'
        for rebuilt in (split, shuffled):
            report = weigh.pool_report(rebuilt, 'objects')
            reference = weigh.pool_report(whole, 'objects')
            self.assertEqual(report['vector'], expected_vector)
            self.assertEqual(report['mass'], expected_mass)
            self.assertEqual(report, reference)

    def test_piecewise_average_never_replaces_the_true_weighted_mean(self):
        # Two shards with different local means; a naive per-shard average of
        # (4 and 0) would give 2, but the true weighted mean is 10/3.
        first = [point(f'a{i}', 'red', 0, 4) for i in range(2)]
        second = [point('b0', 'blue', 0, 2)]
        vault = pool([('shard-a', first), ('shard-b', second)])
        report = weigh.pool_report(vault, 'objects')
        self.assertEqual(report['mass'], '3/1')
        self.assertEqual(report['vector'], ['10/3'])
        single = pool([('only', first + second)])
        self.assertEqual(weigh.pool_report(single, 'objects'), report)
