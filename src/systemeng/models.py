"""Declared model ports and numeric study metrics."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from .concepts import Concept, require_id, require_unique
from .parameters import finite_number, require_units


@dataclass(frozen=True)
class Port:
    """A named numeric input or output with an exact-match unit string. Use `1` for dimensionless quantities.

    Args:
        id: Quantity ID used to connect producers and consumers.
        units: Exact unit string. Use `"1"` for dimensionless quantities.
    """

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
    """A callable with declared input and output ports. The optional `when` selector activates it only for matching concepts.

    Args:
        id: Unique model ID within the study.
        inputs: Declared numeric input ports supplied by parameters or
            upstream models. Use an empty tuple for no numeric inputs.
        outputs: Nonempty tuple of numeric output ports. Each active
            quantity must have one producer.
        evaluate: Function called as `evaluate(concept, inputs)`. The
            inputs are a read-only mapping from declared port IDs to
            numbers. Return all and only the declared output IDs with
            finite numeric values.
        when: Optional decision-ID to option-ID mapping. Every entry must
            match for the model to run. Omit to activate it for all
            concepts.
    """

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
    """A reported quantity with optional inclusive limits and a `min` or `max` objective.

    Args:
        id: ID of a numeric quantity produced by a parameter or model.
        units: Units matching the producer exactly.
        objective: `"min"`, `"max"`, or `None` to omit from Pareto
            ranking.
        minimum: Inclusive lower feasibility limit, or `None`.
        maximum: Inclusive upper feasibility limit, or `None`.
        name: Optional display label.
        utility: Optional single-attribute utility function. It takes a value
            in the metric's units and returns a score in [0, 1]. Models may
            call it explicitly; attaching it does not affect evaluation,
            feasibility, or objectives.
    """

    id: str
    units: str
    objective: Literal["min", "max"] | None = None
    minimum: float | None = None
    maximum: float | None = None
    name: str = ""
    utility: Callable[[float], float] | None = field(default=None, hash=False)

    def __post_init__(self) -> None:
        require_id(self.id)
        require_units(self.units)
        if self.utility is not None and not callable(self.utility):
            raise TypeError(f"Utility for {self.id!r} must be callable")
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

    def port(self) -> Port:
        """Return a port with this metric's ID and units for a model input or output."""
        return Port(self.id, self.units)

    def satisfied_by(self, value: float) -> bool:
        return (self.minimum is None or value >= self.minimum) and (
            self.maximum is None or value <= self.maximum
        )
