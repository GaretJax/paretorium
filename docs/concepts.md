# Concepts

A trade study asks **which design to choose**, but the answer depends on **where it must work** and **what we don't know yet**. The framework keeps those questions separate. In the [workshop backup example](example.md), battery size is a choice the designer controls. Outage duration is a condition the design must face. Electrical load is uncertain. Treating all three as design choices would let the smallest battery “win” by choosing a short outage and a light load.

A **study** brings those pieces together: the architectures worth considering, the assumptions under which to evaluate them, the equations that predict their behavior, and the criteria for comparing them.

## Decisions describe the design, not its performance

A **decision** names a choice, such as battery size. An **option** is one possible answer, such as *small* or *large*. A **concept** is a complete set of answers: *small battery with regulated charger* is one concept, not two. This matters because the value of a battery depends on the charger it is paired with.

The **design space** combines options and applies **compatibility rules**. In the example, two batteries and two chargers give four candidates. The basic charger is not rated for the large battery, so that pair is rejected before any performance calculation. The rejection and its reason are kept. A different pair that can be built but sometimes runs out of energy is **not** incompatible: that is a result to measure, not a reason to remove it from the study.

## Scenarios and parameters describe what the design encounters

A **scenario** lets the same concept face a different operating condition. A two-hour outage and a three-and-a-half-hour outage are two scenarios, not two battery designs. Comparing alternatives within each scenario reveals whether a conclusion depends on the intended use.

A **parameter** supplies a numeric input with a name and units. It can be fixed, like the duration within each outage scenario, or drawn from a **distribution**, like the workshop load. A **parameter case** ties an assumption to a design choice: the regulated charger changes the assumed usable fraction of battery capacity from 0.72 to 0.88. It need not become a new scenario or a separate study. One **sample** supplies one realization of the uncertain inputs for one evaluation.

## Models turn assumptions into consequences

A **model** is a calculation; a **port** is the name and unit of a quantity it consumes or produces. In the workshop, the demand model owns the calculation of energy required, the supply model owns energy available, and the balance model consumes both. Ports let the models share those quantities without copying equations or depending on the order in which someone listed the models.

Consider the small battery with the regulated charger. At an illustrative load of **220 W**, its two-hour outage calculation is:

| Model | Inputs | Output used by the next model |
| --- | --- | --- |
| Demand | 220 W × 2 h | 440 Wh required |
| Supply | 850 Wh × 0.88 usable fraction | 748 Wh available |
| Balance | 748 Wh available − 440 Wh required | 308 Wh reserve |

Keep the architecture and that illustrative load fixed, but switch to the 3.5-hour scenario: demand becomes **770 Wh** and reserve becomes **−22 Wh**. Neither the battery nor the balance equation changed. The scenario changed one input, and the effect propagated through the connected models.

## Metrics say which consequences matter

Not every model output is a **metric**. Demand in Wh is necessary to compute reserve, but the workshop compares designs on reserve, cost, and mass. Declaring a metric tells the study to report a quantity; a **limit** says what is acceptable, and an **objective** says which direction is preferable. Reserve has both: zero is the minimum acceptable value, and more is better. The −22 Wh result therefore counts as a limit violation, not a model error.

An **evaluation result** records one concept, scenario, and sample together with its draws, outputs, metrics, and violations. Across samples, the **feasibility rate** answers “how often did this concept meet all the limits in this scenario?” A **Pareto front** then shows eligible concepts for which no alternative improves one objective without worsening another. It exposes the trade between, for example, greater reserve and lower cost; it does not decide which is worth more to the designer.

For the sampling and comparison details, see [How evaluation works](evaluation.md). For constructors and callable contracts, see the [API reference](reference/studies.md).
