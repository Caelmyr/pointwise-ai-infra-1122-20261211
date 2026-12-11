import unittest

from keystill import dispatch, intake, replays
from keystill.replays.measure import generated, split
from keystill.vault import Invalid, MemoryVault


class TestReplays(unittest.TestCase):
    def test_demo_uses_real_final_reader(self):
        vault = MemoryVault()
        output = replays.demo(vault, 'demo')
        self.assertEqual(output['visible']['mode'], 'final')
        self.assertEqual(output['ranked']['hits'][0], dict(target='sum', score='4/1'))
        self.assertEqual(dispatch.bundle(vault, 'demo')['seal'], output['delivered'])
        self.assertTrue(output['checked']['matches_origin'])
        self.assertEqual(intake.inspect(vault, 'demo')['distinct'], 3)

    def test_rehearsal_reopens_detached_package_and_replays_receipt(self):
        vault = MemoryVault()
        completed = replays.rehearse(vault, 'test')
        self.assertEqual(completed['before']['score'], '2/1')
        self.assertEqual(completed['after']['score'], '0/1')
        self.assertTrue(completed['repeat_equal'])
        self.assertTrue(completed['check']['intact'])
        self.assertIsNone(completed['check']['delivery']['matches_origin'])

    def test_fanout_preserves_frozen_basis_and_exact_moments(self):
        result = replays.fanout(MemoryVault(), 'fan', seed=19, size=19)
        self.assertTrue(result['matching_basis'])
        self.assertTrue(result['matching_moments'])
        self.assertTrue(result['matching_mass'])
        self.assertTrue(result['matching_vector'])
        self.assertTrue(result['matching_package'])
        self.assertEqual(result['package_seal'], result['sharded_seal'])
        self.assertEqual((result['pool'], result['count']), ('fan', 19))

    def test_seed_fixes_candidate_values_and_shared_payloads(self):
        first = generated(101, 22)
        second = generated(101, 22)
        self.assertEqual(first, second)
        self.assertNotEqual(first, generated(102, 22))
        self.assertEqual(first[0]['vector'], first[1]['vector'])
        self.assertEqual(first[0]['key'], first[1]['key'])
        self.assertNotEqual(first[0]['owner'], first[1]['owner'])

    def test_split_keeps_ragged_last_piece_and_identity(self):
        data = generated(101, 14)
        output = split(data, 4)
        self.assertEqual([len(rows) for rows in output.values()], [4, 4, 4, 4, 3])
        self.assertEqual([row for members in output.values() for row in members], data)
        self.assertEqual(output['shard-04'][-1], data[-1])

    def test_bench_runs_with_distinct_real_package_sizes(self):
        output = replays.bench(MemoryVault(), 2)['samples']
        self.assertEqual([row['candidates'] for row in output], [24, 96])
        self.assertLess(output[0]['largest_bytes'], output[1]['largest_bytes'])
        for sample in output:
            self.assertEqual(sample['rounds'], 2)
            self.assertGreater(sample['median_ns'], 0)
            self.assertGreaterEqual(sample['maximum_ns'], sample['median_ns'])

    def test_replay_argument_bounds_fail_before_writes(self):
        vault = MemoryVault()
        for size in [0, 129, True]:
            with self.subTest(size=size), self.assertRaises(Invalid):
                replays.fanout(vault, 'rejected', size=size)
        for rounds in [0, 13]:
            with self.subTest(rounds=rounds), self.assertRaises(Invalid):
                replays.bench(vault, rounds)
        self.assertEqual(vault.names('pools'), [])

    def test_courier_deliveries_have_independent_persisted_heads(self):
        from keystill.replays.courier import cohort

        publisher = MemoryVault()
        results = cohort(publisher, 'cargo', 3)
        package = dispatch.export(publisher, 'cargo')
        self.assertEqual(results['issued'], package['seal'])
        self.assertEqual([row['before'] for row in results['receipts']], ['2/1'] * 3)
        self.assertEqual([row['after'] for row in results['receipts']], ['0/1', '2/1', '0/1'])
        self.assertEqual([row['check']['receipts'] for row in results['receipts']], [1, 0, 1])
        self.assertTrue(all(row['check']['intact'] for row in results['receipts']))

    def test_notice_log_and_shift_checklist_use_same_durable_operation_ids(self):
        from keystill.replays.courier import operator_review, run_notices
        from support import sample

        vault = sample(mode='portable')
        packet = dispatch.export(vault, 'objects')
        first = dict(seal=packet['seal'], owner='red', operation='red-first')
        second = dict(seal=packet['seal'], owner='blue', operation='blue-later')
        replay = run_notices(vault, 'objects', [first, first, second], [1])
        self.assertEqual(replay['initial'], '1/1')
        self.assertEqual([entry['serial'] for entry in replay['received']], [1, 1, 2])
        self.assertEqual([entry['visible'] for entry in replay['received']], ['0/1', '0/1', None])
        history = operator_review(vault, 'objects', ['red-first', 'awaited'])
        self.assertEqual(history['matched'][0]['digest'], replay['received'][0]['receipt'])
        self.assertEqual((history['missing'], history['other']), (['awaited'], ['blue-later']))
