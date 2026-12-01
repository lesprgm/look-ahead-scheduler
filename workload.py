from time import sleep

from task import Task


STEP_MS = 10


def _make_task(
    job_id: int, job_type: str, dependencies: tuple[int, ...], steps: int
) -> Task:
    steps_left = steps

    def step() -> bool:
        nonlocal steps_left
        if steps_left:
            sleep(STEP_MS / 1000)
            steps_left -= 1
        return steps_left == 0

    def run() -> None:
        while not step():
            pass

    return Task(job_id, job_type, dependencies, run, step)


def make_workload() -> list[Task]:
    """Create a fresh instance of the same 24 jobs for each benchmark round."""
    # Each row gives the ID, type, prerequisites, and number of 10 ms steps.
    jobs = (
        (1, "fast", (), 4),
        (2, "fast", (), 3),
        (3, "slow", (), 16),
        (4, "variable", (), 6),
        (5, "fast", (), 5),
        (6, "slow", (), 14),
        (7, "variable", (), 11),
        (8, "fast", (), 4),
        (9, "slow", (1,), 13),
        (10, "variable", (2,), 8),
        (11, "fast", (3, 4), 3),
        (12, "slow", (5,), 17),
        (13, "variable", (6,), 14),
        (14, "fast", (7, 8), 5),
        (15, "slow", (9,), 15),
        (16, "variable", (10, 11), 9),
        (17, "fast", (12, 13), 4),
        (18, "slow", (14,), 18),
        (19, "slow", (15,), 16),
        (20, "variable", (16, 17), 10),
        (21, "fast", (18,), 3),
        (22, "variable", (19,), 7),
        (23, "variable", (20, 21), 13),
        (24, "slow", (22, 23), 14),
    )
    return [_make_task(*job) for job in jobs]
