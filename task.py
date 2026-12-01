from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional


class Mode(str, Enum):
    FIFO = "fifo"
    PREDICTIVE = "predictive"
    ADAPTIVE = "adaptive"
    MLFQ = "mlfq"


@dataclass(frozen=True)
class Task:
    id: int
    type: str
    dependencies: tuple[int, ...]
    run: Callable[[], None]
    # Run one bounded step and return True once the job is complete.
    step: Optional[Callable[[], bool]] = None
