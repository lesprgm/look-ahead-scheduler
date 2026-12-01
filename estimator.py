from collections import defaultdict, deque
from math import isfinite


class Estimator:
    """Learn a separate runtime estimate for each job type."""

    def __init__(self) -> None:
        self._predictions: dict[str, float] = {}
        self._recent_errors: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=5)
        )

    def predict(self, job_type: str) -> float:
        return self._predictions.get(job_type, 100.0)

    def observe(self, job_type: str, actual_ms: float) -> float:
        """Update the estimate and return the pre-update error as a fraction."""
        if not isfinite(actual_ms) or actual_ms <= 0:
            raise ValueError("Measured runtime must be positive and finite")

        previous = self.predict(job_type)
        error = abs(previous - actual_ms) / actual_ms
        self._recent_errors[job_type].append(error)
        self._predictions[job_type] = 0.7 * previous + 0.3 * actual_ms
        return error

    def reliable(self, job_type: str) -> bool:
        errors = self._recent_errors.get(job_type)
        if errors is None or len(errors) < 3:
            return False
        return sum(errors) / len(errors) <= 0.5
