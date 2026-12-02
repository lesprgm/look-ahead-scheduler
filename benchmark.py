from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from statistics import mean, median

from estimator import Estimator
from executor import Executor
from graph import Graph
from scheduler import choose
from task import Mode, Task
from workload import make_workload

JOB_COUNT = 24
ROUNDS = 10
WARM_UP_ROUNDS = 2
POLICY_LABELS = {Mode.ADAPTIVE: "Adaptive", Mode.MLFQ: "MLFQ"}


def make_competing_chain_workload() -> list[Task]:
    # Job 2 starts a long chain that competes with independent jobs.
    chain = (2, 9, 12, 15, 18, 24)
    dependencies = {
        child: (parent,) for parent, child in zip(chain[:-1], chain[1:], strict=True)
    }

    # Keep the original runtimes and give jobs outside the chain no prerequisites.
    return [
        replace(task, dependencies=dependencies.get(task.id, ()))
        for task in make_workload()
    ]


def benchmark_case(
    title: str, make_tasks: Callable[[], list[Task]]
) -> dict[Mode, float]:
    print(f"\n{title}")
    print(f"{'Scheduler':<9} {'Median (ms)':>12} {'Mean prediction error':>22}")

    medians: dict[Mode, float] = {}
    for mode, label in POLICY_LABELS.items():
        # Keep Adaptive's learned estimates across both warmup and measured runs.
        estimator = Estimator()
        measured_times: list[float] = []
        measured_errors: list[float] = []

        for round_number in range(1, ROUNDS + 1):
            # Fresh task progress and dependencies give each round the same work.
            tasks = make_tasks()
            result = Executor(tasks, mode, Graph(tasks), estimator, choose).run()

            if len(result.completed_order) != JOB_COUNT or set(
                result.completed_order
            ) != {task.id for task in tasks}:
                raise RuntimeError(
                    f"{label} did not complete all {JOB_COUNT} jobs exactly once."
                )
            if mode == Mode.ADAPTIVE and len(result.prediction_errors) != JOB_COUNT:
                raise RuntimeError("Adaptive must record one prediction error per job.")

            if round_number > WARM_UP_ROUNDS:
                measured_times.append(result.elapsed_ms)
                measured_errors.extend(result.prediction_errors)

        medians[mode] = median(measured_times)
        error_summary = (
            f"{mean(measured_errors) * 100:.1f}%" if mode == Mode.ADAPTIVE else "n/a"
        )
        print(f"{label:<9} {medians[mode]:>12.1f} {error_summary:>22}")

    return medians


def save_chart(results: dict[str, dict[Mode, float]]) -> None:
    try:
        import matplotlib
    except ModuleNotFoundError as error:
        if error.name != "matplotlib":
            raise
        print(
            "\nInstall Matplotlib for the chart with python3 -m pip install matplotlib"
        )
        return

    # Save a PNG without opening a plotting window.
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4))
    positions = range(len(results))
    width = 0.34
    for mode, offset, color in (
        (Mode.ADAPTIVE, -width / 2, "#4073a4"),
        (Mode.MLFQ, width / 2, "#a0a0a0"),
    ):
        bars = ax.bar(
            [position + offset for position in positions],
            [medians[mode] for medians in results.values()],
            width,
            label=POLICY_LABELS[mode],
            color=color,
        )
        ax.bar_label(bars, fmt="%.1f", padding=3)

    ax.set_xticks(positions, list(results))
    ax.set_title("Median batch time")
    ax.set_ylabel("Time (ms)")
    ax.margins(y=0.22)
    ax.legend(loc="upper left", frameon=False)
    fig.tight_layout()

    output = Path("benchmark-results.png").resolve()
    fig.savefig(str(output), dpi=180)
    plt.close(fig)
    print(f"\nChart saved to {output}")


def main() -> None:
    print(f"{JOB_COUNT} jobs on {Executor.WORKER_COUNT} workers")
    print(
        f"{ROUNDS - WARM_UP_ROUNDS} measured runs per scheduler and workload "
        f"after {WARM_UP_ROUNDS} warmups"
    )

    # Reuse the workload names in the tables and the chart.
    cases = (
        ("Merging branches", make_workload),
        ("Chain with independent jobs", make_competing_chain_workload),
    )
    results = {name: benchmark_case(name, make_tasks) for name, make_tasks in cases}
    save_chart(results)


if __name__ == "__main__":
    main()
