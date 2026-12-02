"""Discrete architectural decisions and compatibility screening."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from itertools import product
from math import prod
from re import fullmatch
from types import MappingProxyType
from typing import Protocol


class Identified(Protocol):
    @property
    def id(self) -> str: ...


def require_id(value: str) -> None:
    if not isinstance(value, str) or not fullmatch(
        r"[A-Za-z0-9_][\w.-]*", value
    ):
        raise ValueError(f"Invalid identifier: {value!r}")


def require_unique(items: Iterable[Identified], kind: str) -> None:
    ids: set[str] = set()
    for item in items:
        require_id(item.id)
        if item.id in ids:
            raise ValueError(f"Duplicate {kind}: {item.id!r}")
        ids.add(item.id)


@dataclass(frozen=True)
class Option:
    """One selectable alternative within a decision. The ID, not the name, identifies it in a concept.

    Args:
        id: Identifier unique within the decision.
        name: Optional display label.
        source: Optional provenance note.
    """

    id: str
    name: str = ""
    source: str = ""


@dataclass(frozen=True)
class Decision:
    """A discrete architectural choice with one or more options.

    Args:
        id: Unique decision identifier.
        options: Nonempty collection of alternatives with distinct IDs.
        name: Optional display label.
    """

    id: str
    options: tuple[Option, ...]
    name: str = ""

    def __post_init__(self) -> None:
        require_id(self.id)
        object.__setattr__(self, "options", tuple(self.options))
        if not self.options:
            raise ValueError(f"Decision {self.id!r} has no options")
        require_unique(self.options, f"option in {self.id}")


@dataclass(frozen=True)
class Concept:
    """An immutable mapping from decision IDs to selected option IDs.

    Args:
        choices: Decision IDs mapped to option IDs. A study requires one
            choice per decision.
    """

    choices: Mapping[str, str] = field(default_factory=dict)
    _design_id: str | None = field(
        default=None, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        for decision, option in self.choices.items():
            require_id(decision)
            require_id(option)
        object.__setattr__(
            self, "choices", MappingProxyType(dict(self.choices))
        )

    @property
    def id(self) -> str:
        """Canonical decision–option key, independent of the design space."""
        return (
            ",".join(f"{k}={v}" for k, v in sorted(self.choices.items()))
            or "baseline"
        )

    @property
    def design_id(self) -> str | None:
        """Short design-space reference (e.g. `D-001`), or None before screening."""
        return self._design_id

    def __getitem__(self, decision: str) -> str:
        return self.choices[decision]

    def matches(self, selector: Mapping[str, str]) -> bool:
        return all(
            self.choices.get(key) == value for key, value in selector.items()
        )


@dataclass(frozen=True)
class CompatibilityRule:
    """A static screening rule. Its check returns true for allowed concepts; its reason describes rejection.

    Args:
        id: Unique rule identifier.
        check: Predicate returning true for allowed concepts.
        reason: Explanation recorded for rejected concepts.
    """

    id: str
    check: Callable[[Concept], bool]
    reason: str

    def __post_init__(self) -> None:
        require_id(self.id)
        if not self.reason.strip():
            raise ValueError(f"Rule {self.id!r} needs a rejection reason")


@dataclass(frozen=True)
class Candidate:
    """A screened concept and the rules it violated.

    Args:
        concept: Architecture that was screened.
        rejected_by: Failed rules, empty when compatible.
    """

    concept: Concept
    rejected_by: tuple[CompatibilityRule, ...]

    @property
    def compatible(self) -> bool:
        return not self.rejected_by


@dataclass(frozen=True)
class DesignSpace:
    """A catalog of decisions and rules that enumerates and screens their Cartesian product.

    Args:
        decisions: Choices to combine. Empty yields one baseline concept.
        rules: Compatibility rules applied to each candidate.
    """

    decisions: tuple[Decision, ...] = ()
    rules: tuple[CompatibilityRule, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "decisions", tuple(self.decisions))
        object.__setattr__(self, "rules", tuple(self.rules))
        require_unique(self.decisions, "decision")
        require_unique(self.rules, "compatibility rule")

    @cached_property
    def _option_indices(self) -> dict[str, dict[str, int]]:
        return {
            decision.id: {
                option_id: i
                for i, option_id in enumerate(
                    sorted(o.id for o in decision.options)
                )
            }
            for decision in sorted(self.decisions, key=lambda d: d.id)
        }

    @cached_property
    def _design_id_width(self) -> int:
        return max(3, len(str(prod(map(len, self._option_indices.values())))))

    def validate_selector(self, choices: Mapping[str, str]) -> None:
        catalog = self._option_indices
        for key, value in choices.items():
            if key not in catalog or value not in catalog[key]:
                raise ValueError(f"Unknown decision/option: {key}={value}")

    def screen(self, concept: Concept) -> Candidate:
        """Validate, assign a design ID, and check compatibility.

        The ID is the one-based rank in the full product, ordered by decision
        ID and then by option ID. Rejected candidates keep their IDs.
        """
        self.validate_selector(concept.choices)
        missing = self._option_indices.keys() - concept.choices.keys()
        if missing:
            raise ValueError(f"Missing decision choices: {sorted(missing)}")

        rank = 0
        for key, indices in self._option_indices.items():
            rank = rank * len(indices) + indices[concept[key]]
        design_id = f"D-{rank + 1:0{self._design_id_width}d}"
        if concept.design_id != design_id:
            # Do not mutate caller-owned concepts or their IDs in other spaces.
            concept = Concept(concept.choices)
            object.__setattr__(concept, "_design_id", design_id)
        return Candidate(
            concept, tuple(r for r in self.rules if not r.check(concept))
        )

    def candidates(self) -> Iterable[Candidate]:
        keys = [d.id for d in self.decisions]
        for selection in product(
            *((o.id for o in d.options) for d in self.decisions)
        ):
            yield self.screen(Concept(dict(zip(keys, selection, strict=True))))
