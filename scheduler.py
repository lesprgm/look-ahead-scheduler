
from task import Mode


def choose(ready_jobs, mode, graph=None, estimator=None):
    if not ready_jobs:
        raise ValueError("No ready jobs available")

    # FIFO scheduling
    if mode == Mode.FIFO:
        return ready_jobs[0]

    # Predictive scheduling
    if mode == Mode.PREDICTIVE:
        return max(
            ready_jobs,
            key=lambda job_id: graph.remaining_path_ms(
                job_id, estimator
            )
        )

    # Adaptive scheduling
    if mode == Mode.ADAPTIVE:
        all_reliable = all(
            estimator.reliable(graph.get_task(job_id).type)
            for job_id in ready_jobs
        )

        if all_reliable:
            return choose(
                ready_jobs, Mode.PREDICTIVE, graph, estimator
            )

        return choose(ready_jobs, Mode.FIFO)

    raise NotImplementedError("Scheduling mode not implemented")
