# look-ahead-scheduler

## Connecting the executor

- Start each benchmark round with a new `Graph(make_workload())` and use
  `graph.initial_ready()` to fill the ready queue. Append the IDs returned by
  `graph.finish(job_id)` when a job completes. Keep ready IDs in arrival order
  for FIFO and tie-breaking.
- Each workload task has `run()` to finish the job and `step()` to run one
  10 ms sleep step. `step()` returns `True` on completion. MLFQ can requeue the
  same unfinished task after a time slice and resume it with another `step()`.
  Only one worker should run a given task at a time.
- Keep one `Estimator()` across the Adaptive benchmark rounds. Call
  `estimator.observe(task.type, actual_ms)` once per completed job. It returns
  the absolute percentage error as a fraction (`0.25` means 25%). Use the same
  lock for scheduling decisions, estimator updates, and graph updates. Run the
  work itself outside that lock.

Run `python3 -m unittest test_graph_estimator_workload` for the graph, estimator,
and workload checks, and `python3 test_scheduler.py` for the scheduler checks.
