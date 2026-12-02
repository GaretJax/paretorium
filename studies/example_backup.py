"""Editable example: screen backup power systems for a small workshop.

All numbers are illustrative, not equipment specifications.
"""

from collections.abc import Mapping

from paretorium import (
    CompatibilityRule,
    Concept,
    Decision,
    DesignSpace,
    Metric,
    Model,
    Option,
    Parameter,
    ParameterCase,
    Port,
    Scenario,
    Study,
    Triangular,
)


def demand(_concept: Concept, inputs: Mapping[str, float]) -> dict[str, float]:
    return {"demand_wh": inputs["load_w"] * inputs["duration_h"]}


def supply(concept: Concept, inputs: Mapping[str, float]) -> dict[str, float]:
    capacity, mass, price = {
        "small": (850, 9, 430),
        "large": (1500, 18, 710),
    }[concept["battery"]]
    charger_price = {"basic": 0, "regulated": 140}[concept["charger"]]
    return {
        "usable_wh": capacity * inputs["usable_fraction"],
        "mass_kg": mass,
        "cost_usd": price + charger_price,
    }


def balance(
    _concept: Concept, inputs: Mapping[str, float]
) -> dict[str, float]:
    return {"reserve_wh": inputs["usable_wh"] - inputs["demand_wh"]}


study = Study(
    id="workshop_backup",
    design_space=DesignSpace(
        decisions=(
            Decision("battery", (Option("small"), Option("large"))),
            Decision("charger", (Option("basic"), Option("regulated"))),
        ),
        rules=(
            CompatibilityRule(
                "charger_rating",
                lambda c: (
                    c["battery"] != "large" or c["charger"] == "regulated"
                ),
                "The basic charger is not rated for the large battery.",
            ),
        ),
    ),
    parameters=(
        Parameter(
            "load_w",
            "Average load",
            "W",
            Triangular(180, 220, 270),
            source="Illustrative demand range.",
        ),
        Parameter("duration_h", "Backup duration", "h", 2),
        Parameter(
            "usable_fraction",
            "Usable capacity fraction",
            "1",
            0.72,
            cases=(ParameterCase({"charger": "regulated"}, 0.88),),
        ),
    ),
    # Order doesn't matter: the graph puts demand and supply before balance.
    models=(
        Model(
            "balance",
            (Port("demand_wh", "Wh"), Port("usable_wh", "Wh")),
            (Port("reserve_wh", "Wh"),),
            balance,
        ),
        Model(
            "demand",
            (Port("load_w", "W"), Port("duration_h", "h")),
            (Port("demand_wh", "Wh"),),
            demand,
        ),
        Model(
            "supply",
            (Port("usable_fraction", "1"),),
            (
                Port("usable_wh", "Wh"),
                Port("mass_kg", "kg"),
                Port("cost_usd", "USD"),
            ),
            supply,
        ),
    ),
    metrics=(
        Metric("cost_usd", "USD", objective="min"),
        Metric("mass_kg", "kg", objective="min"),
        Metric("reserve_wh", "Wh", objective="max", minimum=0),
    ),
    scenarios=(
        Scenario("short_outage"),
        Scenario("long_outage", overrides={"duration_h": 3.5}),
    ),
)
