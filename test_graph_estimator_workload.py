import unittest
from collections import Counter
from unittest.mock import patch

from estimator import Estimator
from graph import Graph
from scheduler import choose
from task import Mode, Task
from workload import STEP_MS, make_workload


def job(job_id, dependencies=()):
    return Task(job_id, "fast", dependencies, lambda: None)


class GraphTests(unittest.TestCase):
    def test_rejects_invalid_graphs(self):
        for tasks, message in (
            ([job("a")], "integer"),
            ([job(1), job(1)], "Duplicate"),
            ([job(1, (2,))], "invalid dependency"),
            ([job(1), job(2, (1, 1))], "repeats dependency"),
            ([job(1, (1,))], "cycle"),
            ([job(1, (2,)), job(2, (1,))], "cycle"),
        ):
            with self.subTest(tasks=tasks):
                with self.assertRaisesRegex(ValueError, message):
                    Graph(tasks)

    def test_unlocks_job_after_its_last_prerequisite(self):
        graph = Graph([job(2), job(1), job(3, (1, 2))])
        ready = graph.initial_ready()
        self.assertEqual(ready, [2, 1])
        ready.clear()
        self.assertEqual(graph.initial_ready(), [2, 1])
        with self.assertRaisesRegex(ValueError, "unfinished prerequisites"):
            graph.finish(3)
        self.assertEqual(graph.finish(2), [])
        self.assertEqual(graph.finish(1), [3])
        self.assertEqual(graph.finish(3), [])
        with self.assertRaisesRegex(ValueError, "already finished"):
            graph.finish(3)

    def test_scores_the_longest_path_and_uses_updated_estimates(self):
        graph = Graph([job(1), job(2, (1,)), job(3, (1,)), job(4, (3,))])
        estimator = Estimator()
        self.assertEqual(graph.remaining_path_ms(1, estimator), 300)
        estimator.observe("fast", 200)
        self.assertEqual(graph.remaining_path_ms(1, estimator), 390)
        graph.finish(1)
        self.assertEqual(graph.remaining_path_ms(1, estimator), 0)
        self.assertEqual(graph.remaining_path_ms(3, estimator), 260)


class EstimatorTests(unittest.TestCase):
    def test_prediction_and_error_are_per_type(self):
        estimator = Estimator()
        self.assertEqual(estimator.predict("fast"), 100)
        self.assertEqual(estimator.observe("fast", 50), 1)
        self.assertEqual(estimator.predict("fast"), 85)
        self.assertEqual(estimator.predict("slow"), 100)
        for actual_ms in (0, -1, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                estimator.observe("fast", actual_ms)
        self.assertEqual(estimator.predict("fast"), 85)

    def test_reliability_requires_three_observations_and_uses_last_five(self):
        estimator = Estimator()
        for _ in range(2):
            estimator.observe("slow", 100)
        self.assertFalse(estimator.reliable("slow"))
        estimator.observe("slow", 100)
        self.assertTrue(estimator.reliable("slow"))

        estimator.observe("fast", 10)
        for _ in range(4):
            estimator.observe("fast", estimator.predict("fast"))
        self.assertFalse(estimator.reliable("fast"))
        estimator.observe("fast", estimator.predict("fast"))
        self.assertTrue(estimator.reliable("fast"))


class WorkloadTests(unittest.TestCase):
    @patch("workload.sleep")
    def test_steps_resume_and_each_round_starts_fresh(self, sleeper):
        first = make_workload()[0]
        fresh = make_workload()[0]
        self.assertFalse(first.step())
        first.run()
        self.assertTrue(first.step())
        self.assertEqual(sleeper.call_count, 4)
        fresh.run()
        self.assertEqual(sleeper.call_count, 8)
        sleeper.assert_called_with(STEP_MS / 1000)

    def test_existing_policies_can_dispatch_the_whole_workload(self):
        for mode in (Mode.FIFO, Mode.PREDICTIVE, Mode.ADAPTIVE):
            with self.subTest(mode=mode):
                tasks = make_workload()
                self.assertEqual(
                    Counter(task.type for task in tasks),
                    {"fast": 8, "slow": 8, "variable": 8},
                )
                graph = Graph(tasks)
                estimator = Estimator()
                ready = graph.initial_ready()
                finished = set()
                while ready:
                    job_id = choose(ready, mode, graph, estimator)
                    ready.remove(job_id)
                    task = graph.get_task(job_id)
                    self.assertNotIn(job_id, finished)
                    self.assertTrue(finished.issuperset(task.dependencies))
                    with patch("workload.sleep") as sleeper:
                        task.run()
                    estimator.observe(task.type, sleeper.call_count * STEP_MS)
                    finished.add(job_id)
                    ready.extend(graph.finish(job_id))
                self.assertEqual(finished, {task.id for task in tasks})
