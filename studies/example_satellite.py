"""Synthetic Earth-observation satellite tradespace, not a mission design.

Options and equations are illustrative and independent of coursework data.
"""

from collections.abc import Mapping

from paretorium import (
    Beta,
    CompatibilityRule,
    Concept,
    Decision,
    DesignSpace,
    Discrete,
    Lognormal,
    Metric,
    Model,
    Option,
    Parameter,
    ParameterCase,
    Port,
    Scenario,
    Study,
    Triangular,
    Uniform,
)
from paretorium.utility import LinearUtility, PchipUtility

_MIN_DELIVERED_AREA = 3_000

cost = Metric("cost", "MUSD", name="Mission cost", objective="min")
resolution = Metric(
    "resolution",
    "m",
    name="Ground resolution",
    objective="min",
    utility=LinearUtility(zero_at=10, one_at=2),
)
area = Metric(
    "delivered_area",
    "km²/day",
    name="Delivered area",
    objective="max",
    minimum=_MIN_DELIVERED_AREA,
    utility=LinearUtility(zero_at=_MIN_DELIVERED_AREA, one_at=15_000),
)
launch_mass = Metric("launch_mass", "kg", name="Launch mass", maximum=350)
power_margin = Metric(
    "power_margin",
    "W",
    name="Power margin",
    minimum=0,
    utility=PchipUtility(points=((0, 0.0), (10, 0.6), (30, 1.0))),
)
science = Metric("science_value", "1", name="Science value")
operations = Metric("operations_value", "1", name="Operations value")


def hardware(c: Concept, p: Mapping[str, float]) -> dict[str, float]:
    # kg, MUSD, watts, nominal resolution (m) and swath (km) at 500 km.
    imager_mass, imager_cost, imager_w, gsd, swath = {
        "survey": (32, 12, 68, 2.2, 25),
        "wide": (64, 21, 118, 3.0, 58),
        "detail": (105, 34, 170, 0.9, 11),
    }[c["imager"]]
    array_mass, array_cost, rated_w = {
        "body": (30, 4, 265),
        "deployable": (68, 10, 430),
    }[c["array"]]
    radio_mass, radio_cost, radio_w, downlink_rate = {
        "standard": (15, 6, 36, 0.085),
        "fast": (31, 13, 80, 0.32),
    }[c["radio"]]
    recorder_mass, recorder_cost, recorder_w, storage = {
        "small": (7, 2, 5, 140),
        "large": (14, 5, 11, 900),
    }[c["recorder"]]
    altitude_addition = (p["altitude_km"] - 480) / 100
    return {
        "launch_mass": 125
        + imager_mass
        + array_mass
        + radio_mass
        + recorder_mass
        + 8 * altitude_addition,
        "cost": 28
        + imager_cost
        + array_cost
        + radio_cost
        + recorder_cost
        + 4 * altitude_addition,
        "rated_power": rated_w,
        "power_demand": 105 + imager_w + radio_w + recorder_w,
        "gsd_at_500": gsd,
        "swath_at_500": swath,
        "downlink_rate": downlink_rate,
        "storage": storage,
    }


def imaging(_c: Concept, p: Mapping[str, float]) -> dict[str, float]:
    scale = p["altitude_km"] / 500
    return {
        "resolution": p["gsd_at_500"] * scale,
        # The effective searched strip length is illustrative, not orbital mechanics.
        "collectable_area": p["swath_at_500"]
        * scale
        * 220
        * p["imaging_hours"]
        * p["clear_fraction"],
    }


def delivery(_c: Concept, p: Mapping[str, float]) -> dict[str, float]:
    # Storage is assumed to turn over twice per day. Denser imagery costs
    # more recorder capacity and downlink time per square kilometre.
    volume_per_area = 0.075 * p["coding_factor"] / p["resolution"] ** 2
    daily_volume = min(
        3600 * p["downlink_rate"] * p["contact_hours"], 2 * p["storage"]
    )
    return {
        "delivered_area": min(
            p["collectable_area"], daily_volume / volume_per_area
        )
    }


def power(_c: Concept, p: Mapping[str, float]) -> dict[str, float]:
    return {
        "power_margin": p["rated_power"] * p["array_factor"]
        - p["power_demand"]
    }


def _sau(metric: Metric, value: float) -> float:
    curve = metric.utility
    if curve is None:
        raise ValueError(f"No utility curve for {metric.id}")
    return curve(value)


def evaluate_science(_c: Concept, p: Mapping[str, float]) -> dict[str, float]:
    coverage = _sau(area, p[area.id])
    detail = _sau(resolution, p[resolution.id])
    return {science.id: 0.70 * coverage + 0.30 * detail}


def evaluate_operations(
    _c: Concept, p: Mapping[str, float]
) -> dict[str, float]:
    coverage = _sau(area, p[area.id])
    margin = _sau(power_margin, p[power_margin.id])
    return {operations.id: 0.30 * coverage + 0.70 * margin}


science_mau = Model(
    id="score_science",
    inputs=(area.port(), resolution.port()),
    outputs=(science.port(),),
    evaluate=evaluate_science,
)
operations_mau = Model(
    id="score_operations",
    inputs=(area.port(), power_margin.port()),
    outputs=(operations.port(),),
    evaluate=evaluate_operations,
)


def _decision(id: str, *options: str) -> Decision:
    return Decision(id, tuple(Option(option) for option in options))


study = Study(
    id="synthetic_observation_satellite",
    design_space=DesignSpace(
        decisions=(
            _decision("imager", "survey", "wide", "detail"),
            _decision("orbit", "low", "mid", "high"),
            _decision("array", "body", "deployable"),
            _decision("radio", "standard", "fast"),
            _decision("recorder", "small", "large"),
        ),
        rules=(
            CompatibilityRule(
                "detail_bus_interface",
                lambda c: (
                    c["imager"] != "detail" or c["array"] == "deployable"
                ),
                "The detail imager requires the deployable-array bus interface.",
            ),
            CompatibilityRule(
                "recorder_interface",
                lambda c: c["radio"] != "fast" or c["recorder"] == "large",
                "Only the large recorder supports the fast radio interface.",
            ),
        ),
    ),
    parameters=(
        Parameter(
            "altitude_km",
            "Orbital altitude",
            "km",
            480,
            cases=(
                ParameterCase({"orbit": "mid"}, 620),
                ParameterCase({"orbit": "high"}, 760),
            ),
        ),
        Parameter(
            "clear_fraction",
            "Cloud-free fraction",
            "1",
            Beta(5, 4, low=0.40, high=0.80),
        ),
        Parameter(
            "imaging_hours",
            "Imaging time per day",
            "h/day",
            Triangular(0.9, 1.4, 1.8),
        ),
        Parameter(
            "contact_hours",
            "Contact time per day",
            "h/day",
            Triangular(0.70, 1.00, 1.40),
        ),
        Parameter(
            "array_factor",
            "Available fraction of rated power",
            "1",
            Uniform(0.91, 0.99),
            cases=(ParameterCase({"array": "body"}, Uniform(0.89, 0.96)),),
        ),
        Parameter(
            "coding_factor",
            "Imagery data volume multiplier",
            "1",
            Lognormal(mean=1, cv=0.18),
            source="Illustrative scene-to-scene variation for survey and wide imagers",
            cases=(
                ParameterCase(
                    {"imager": "detail"},
                    Discrete((0.85, 1.0, 1.2), (0.2, 0.55, 0.25)),
                    source="Illustrative preset coding profiles for the detail imager",
                ),
            ),
        ),
    ),
    models=(
        Model(
            "delivery",
            (
                Port("collectable_area", "km²/day"),
                resolution.port(),
                Port("contact_hours", "h/day"),
                Port("downlink_rate", "Gbit/s"),
                Port("storage", "Gbit"),
                Port("coding_factor", "1"),
            ),
            (area.port(),),
            delivery,
        ),
        Model(
            "imaging",
            (
                Port("altitude_km", "km"),
                Port("swath_at_500", "km"),
                Port("gsd_at_500", "m"),
                Port("imaging_hours", "h/day"),
                Port("clear_fraction", "1"),
            ),
            (resolution.port(), Port("collectable_area", "km²/day")),
            imaging,
        ),
        Model(
            "power",
            (
                Port("rated_power", "W"),
                Port("power_demand", "W"),
                Port("array_factor", "1"),
            ),
            (power_margin.port(),),
            power,
        ),
        Model(
            "hardware",
            (Port("altitude_km", "km"),),
            (
                launch_mass.port(),
                cost.port(),
                Port("rated_power", "W"),
                Port("power_demand", "W"),
                Port("gsd_at_500", "m"),
                Port("swath_at_500", "km"),
                Port("downlink_rate", "Gbit/s"),
                Port("storage", "Gbit"),
            ),
            hardware,
        ),
        science_mau,
        operations_mau,
    ),
    metrics=(
        cost,
        resolution,
        area,
        launch_mass,
        power_margin,
        science,
        operations,
    ),
    scenarios=(
        Scenario("nominal", name="Nominal operations"),
        Scenario(
            "constrained",
            name="Constrained operations",
            overrides={
                "contact_hours": Triangular(0.25, 0.45, 0.75),
                "array_factor": 0.84,
            },
            source="Illustrative contact loss and power derating.",
        ),
    ),
)
