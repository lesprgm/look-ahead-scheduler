import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Sequence

from estimator import Estimator
from graph import Graph
from task import Mode, Task


@dataclass
class RunResult:
    elapsed_ms: float
    prediction_errors: list[float]
    completed_order: list[int]


class Executor:
    #Run a dependency graph on four workers

    WORKER_COUNT = 4
    SLICE_STEPS = (1, 2, 4)  # Highest to lowest priority, in 10 ms steps

    def __init__(
        self,
        tasks: Sequence[Task],
        mode: Mode,
        graph: Graph,
        estimator: Estimator,
        choose_next: Callable[[list[int], Mode, Graph, Estimator], int],
    ) -> None:
        if not tasks:
            raise ValueError("The executor needs at least one task.")

        self.tasks = {task.id: task for task in tasks}
        if len(self.tasks) != len(tasks):
            raise ValueError("Task IDs must be unique.")

        self.mode = mode
        self.graph = graph
        self.estimator = estimator
        self.choose_next = choose_next
        queue_count = len(self.SLICE_STEPS) if mode == Mode.MLFQ else 1
        self.ready: list[deque[int]] = [deque() for _ in range(queue_count)]
        self.running: set[int] = set()
        self.completed_order: list[int] = []
        self.prediction_errors: list[float] = []
        self.failure: Exception | None = None
        self._used = False

        # One lock protects the queues, graph, and estimator. Idle workers wait here.
        self.condition = threading.Condition()

    def _queue_ready(self, job_ids: Sequence[int]) -> None:
        """Add newly eligible jobs to the highest queue while holding the lock."""
        for job_id in job_ids:
            if job_id not in self.tasks:
                raise ValueError(f"Graph returned unknown task ID {job_id}.")

            already_queued = any(job_id in queue for queue in self.ready)
            if already_queued or job_id in self.running or job_id in self.completed_order:
                raise ValueError(f"Graph returned task {job_id} more than once.")
            self.ready[0].append(job_id)

    def _execute(self, task: Task, level: int) -> bool:
        """Run one dispatch and return whether the job finished."""
        if self.mode != Mode.MLFQ:
            task.run()
            return True

        if task.step is None:
            raise ValueError(f"MLFQ task {task.id} needs a step function.")

        for _ in range(self.SLICE_STEPS[level]):
            if task.step():
                return True
        return False

    def _worker(self) -> None:
        try:
            while True:
                with self.condition:
                    self.condition.wait_for(
                        lambda: any(self.ready)
                        or self.failure is not None
                        or len(self.completed_order) == len(self.tasks)
                    )
                    if self.failure is not None or len(self.completed_order) == len(self.tasks):
                        return

                    # MLFQ takes the oldest job in the highest nonempty queue.
                    level = next(i for i, queue in enumerate(self.ready) if queue)
                    queue = self.ready[level]
                    if self.mode == Mode.MLFQ:
                        job_id = queue.popleft()
                        predicted_ms = None
                    else:
                        job_id = self.choose_next(
                            list(queue), self.mode, self.graph, self.estimator
                        )
                        queue.remove(job_id)
                        predicted_ms = self.estimator.predict(self.tasks[job_id].type)

                    task = self.tasks[job_id]
                    if any(dep not in self.completed_order for dep in task.dependencies):
                        raise RuntimeError(f"Job {job_id} started before its prerequisites.")
                    self.running.add(job_id)

                # Release the lock while the job runs so other workers can dispatch.
                start = time.perf_counter()
                finished = self._execute(task, level)
                actual_ms = (time.perf_counter() - start) * 1000

                with self.condition:
                    if self.failure is not None:
                        return

                    self.running.remove(job_id)
                    if finished:
                        if predicted_ms is not None:
                            self.estimator.observe(task.type, actual_ms)
                            # Compare with the prediction made when the job started.
                            self.prediction_errors.append(
                                abs(predicted_ms - actual_ms) / actual_ms
                            )
                        self.completed_order.append(job_id)
                        self._queue_ready(self.graph.finish(job_id))
                    else:
                        # Resume at the next lower queue, or at the tail of the lowest.
                        next_level = min(level + 1, len(self.ready) - 1)
                        self.ready[next_level].append(job_id)

                    if (
                        not any(self.ready)
                        and not self.running
                        and len(self.completed_order) < len(self.tasks)
                    ):
                        raise RuntimeError("Jobs remain unfinished but none can run.")
                    self.condition.notify_all()

        except Exception as error:
            # Wake idle workers so run() can join them and report the failure.
            with self.condition:
                if self.failure is None:
                    self.failure = error
                self.condition.notify_all()

    def run(self) -> RunResult:
        with self.condition:
            if self._used:
                raise RuntimeError("Create a new executor for each benchmark round.")
            self._used = True
            self._queue_ready(self.graph.initial_ready())
            if not any(self.ready):
                raise RuntimeError("Graph has no initially ready jobs.")

        start = time.perf_counter()
        workers = [
            threading.Thread(target=self._worker, name=f"worker-{i + 1}")
            for i in range(self.WORKER_COUNT)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        elapsed_ms = (time.perf_counter() - start) * 1000

        if self.failure is not None:
            raise RuntimeError("A worker failed.") from self.failure
        if len(self.completed_order) != len(self.tasks):
            raise RuntimeError("Not all jobs finished.")

        return RunResult(
            elapsed_ms=elapsed_ms,
            prediction_errors=self.prediction_errors.copy(),
            completed_order=self.completed_order.copy(),
        )
