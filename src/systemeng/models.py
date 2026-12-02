"""Declared model ports and numeric study metrics."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from .concepts import Concept, require_id, require_unique
from .parameters import finite_number, require_units


@dataclass(frozen=True)
class Port:
    id: str
    units: str

    def __post_init__(self) -> None:
        require_id(self.id)
        require_units(self.units)


type ModelFunction = Callable[
    [Concept, Mapping[str, float]], Mapping[str, float]
]


@dataclass(frozen=True)
class Model:
    id: str
    inputs: tuple[Port, ...]
    outputs: tuple[Port, ...]
    evaluate: ModelFunction
    when: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        require_id(self.id)
        object.__setattr__(self, "inputs", tuple(self.inputs))
        object.__setattr__(self, "outputs", tuple(self.outputs))
        object.__setattr__(self, "when", MappingProxyType(dict(self.when)))
        require_unique(self.inputs, f"input port of {self.id}")
        require_unique(self.outputs, f"output port of {self.id}")
        if not self.outputs or not callable(self.evaluate):
            raise ValueError(f"Model {self.id!r} needs outputs and a callable")


@dataclass(frozen=True)
class Metric:
    id: str
    units: str
    objective: Literal["min", "max"] | None = None
    minimum: float | None = None
    maximum: float | None = None
    name: str = ""

    def __post_init__(self) -> None:
        require_id(self.id)
        require_units(self.units)
        if self.objective not in (None, "min", "max"):
            raise ValueError(f"Invalid objective for {self.id!r}")
        if self.minimum is not None:
            finite_number(self.minimum, f"{self.id} minimum")
        if self.maximum is not None:
            finite_number(self.maximum, f"{self.id} maximum")
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError(f"Minimum exceeds maximum for {self.id!r}")

    def satisfied_by(self, value: float) -> bool:
        return (self.minimum is None or value >= self.minimum) and (
            self.maximum is None or value <= self.maximum
        )
