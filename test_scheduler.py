
from scheduler import choose
from task import Mode


class MockGraph:
    def remaining_path_ms(self, job_id, estimator):
        scores = {
            3: 100,
            1: 450,
            5: 700,
            2: 250
        }
        return scores[job_id]


ready_jobs = [3, 1, 5, 2]
graph = MockGraph()

fifo_result = choose(ready_jobs, Mode.FIFO)

predictive_result = choose(
    ready_jobs, Mode.PREDICTIVE, graph
)

assert fifo_result == 3
assert predictive_result == 5

print("FIFO selected:", fifo_result)
print("Predictive selected:", predictive_result)
print("All tests passed!")

class TieGraph:
    def remaining_path_ms(self, job_id, estimator):
        return 500


tie_result = choose(
    [4, 2, 7], Mode.PREDICTIVE, TieGraph()
)

assert tie_result == 4

print("Tie-breaking selected:", tie_result)
print("Tie-breaking test passed!")


from task import Task


class AdaptiveGraph(MockGraph):
    def get_task(self, job_id):
        types = {
            3: "fast",
            1: "slow",
            5: "variable",
            2: "fast"
        }

        return Task(job_id, types[job_id], (), lambda: None)


class MockEstimator:
    def __init__(self, reliable_types):
        self.reliable_types = reliable_types

    def reliable(self, job_type):
        return job_type in self.reliable_types


adaptive_graph = AdaptiveGraph()

# Test 1: All job types are reliable
estimator = MockEstimator({"fast", "slow", "variable"})

result = choose(
    ready_jobs, Mode.ADAPTIVE, adaptive_graph, estimator
)

assert result == 5
print("Adaptive (reliable) selected:", result)


# Test 2: One job type is unreliable
estimator = MockEstimator({"fast", "slow"})

result = choose(
    ready_jobs, Mode.ADAPTIVE, adaptive_graph, estimator
)

assert result == 3
print("Adaptive (unreliable) selected:", result)

print("Adaptive tests passed!")


# Test empty ready queue
try:
    choose([], Mode.FIFO)
except ValueError:
    print("Empty queue test passed!")
else:
    raise AssertionError("Expected ValueError")


# Test a single ready job
assert choose([5], Mode.FIFO) == 5

assert choose(
    [5], Mode.PREDICTIVE, graph
) == 5

print("Single job tests passed!")


# Test when no job types are reliable
estimator = MockEstimator(set())

assert choose(
    ready_jobs, Mode.ADAPTIVE, adaptive_graph, estimator
) == 3

print("No reliable estimates test passed!")


# Test that the scheduler does not modify the ready queue
original_queue = ready_jobs.copy()

choose(ready_jobs, Mode.PREDICTIVE, graph)

assert ready_jobs == original_queue

print("Queue preservation test passed!")

print("All edge-case tests passed!")

