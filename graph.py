from collections import deque
from typing import Iterable

from estimator import Estimator
from task import Task


class Graph:
    """Track prerequisites and completion for one run of a job batch."""

    def __init__(self, tasks: Iterable[Task]) -> None:
        self._tasks: dict[int, Task] = {}
        for task in tasks:
            if type(task.id) is not int:
                raise ValueError(f"Job ID must be an integer: {task.id!r}")
            if task.id in self._tasks:
                raise ValueError(f"Duplicate job ID: {task.id}")
            self._tasks[task.id] = task

        self._dependents: dict[int, list[int]] = {job_id: [] for job_id in self._tasks}
        self._pending: dict[int, int] = {}
        for task in self._tasks.values():
            dependencies: set[int] = set()
            for dependency in task.dependencies:
                if type(dependency) is not int or dependency not in self._tasks:
                    raise ValueError(f"Job {task.id} has invalid dependency {dependency!r}")
                if dependency in dependencies:
                    raise ValueError(f"Job {task.id} repeats dependency {dependency}")
                dependencies.add(dependency)
                self._dependents[dependency].append(task.id)
            self._pending[task.id] = len(dependencies)

        self._initial_ready = [
            job_id for job_id, count in self._pending.items() if count == 0
        ]
        pending = self._pending.copy()
        ready = deque(self._initial_ready)
        order: list[int] = []
        while ready:
            job_id = ready.popleft()
            order.append(job_id)
            for dependent in self._dependents[job_id]:
                pending[dependent] -= 1
                if pending[dependent] == 0:
                    ready.append(dependent)
        if len(order) != len(self._tasks):
            raise ValueError("Job dependencies contain a cycle")

        self._reverse_order = tuple(reversed(order))
        self._finished: set[int] = set()

    def get_task(self, job_id: int) -> Task:
        return self._tasks[job_id]

    def initial_ready(self) -> list[int]:
        return self._initial_ready.copy()

    def finish(self, job_id: int) -> list[int]:
        """Mark a job complete and return jobs that just became ready."""
        if job_id in self._finished:
            raise ValueError(f"Job {job_id} already finished")
        if self._pending[job_id] != 0:
            raise ValueError(f"Job {job_id} still has unfinished prerequisites")

        self._finished.add(job_id)
        newly_ready = []
        for dependent in self._dependents[job_id]:
            self._pending[dependent] -= 1
            if self._pending[dependent] == 0:
                newly_ready.append(dependent)
        return newly_ready

    def remaining_path_ms(self, job_id: int, estimator: Estimator) -> float:
        """Count the job itself and its longest estimated unfinished downstream path."""
        paths: dict[int, float] = {}
        for current in self._reverse_order:
            if current in self._finished:
                paths[current] = 0.0
                continue
            downstream = max(
                (paths[dependent] for dependent in self._dependents[current]),
                default=0.0,
            )
            paths[current] = estimator.predict(self._tasks[current].type) + downstream
        return paths[job_id]
