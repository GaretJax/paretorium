# paretorium backlog

Open work from the coursework parity review and subsequent discussions.
Items in **Parked** are recorded for later, not queued for the next pass.

## Tradespaces and reports

- [x] **Shared axes across outcome plots.** Set `x_domain` or `y_domain`
  explicitly, or use `joint_outcome_atlas()` for figures with shared scales
  and histogram bins.
- [x] **Metric-pair comparison grids.** `comparison_grid()` plots caller-selected
  pairs with optional quantitative color and point area on shared scales.
- [x] **Visible design labels.** `label_designs` annotates selected summary dots
  in tradespaces and comparison grids in PDF, SVG, and HTML.
- [ ] **Richer highlights.** Allow a union of option combinations, with all
  selectors within each combination required to match. Preserve the overall
  Pareto front when showing a highlighted subset's front. Support emphasizing
  one design in a Monte Carlo cloud while leaving the others visible.

## Utility and uncertainty

- [x] **Shape-preserving cubic SAU curve.** `paretorium.utility.PchipUtility`
  is available alongside the linear and piecewise-linear curves.
- [x] **Weighted geometric mean helper.** Use
  `paretorium.utility.weighted_geometric_mean()` inside ordinary MAU models.
- [ ] **Realized input draws.** Plot sampled parameter values from evaluations
  by scenario and selected design, separately from the declared assumptions.
- [ ] **Extend the parameter atlas.** Add binomial probability-mass plots and
  allow custom distributions to provide plotting data without sampling.

## Batch runs and interchange

- [ ] **Parallel evaluation.** Offer opt-in workers for large runs while
  preserving seed semantics, paired draws, and reproducible result ordering.
  Keep serial streaming available.
- [ ] **Progress reporting.** Give long CLI runs progress feedback without
  mixing messages into machine-readable result output.
- [x] **Tabular interchange.** Export run results as a CSV bundle and
  architectural-importance analysis as an Excel workbook.

## Parked

- [ ] **Matched-design shift chart.** Connect the same design across scenarios
  or between a deterministic baseline and Monte Carlo summaries. Draw both
  fronts on common axes and report unmatched designs rather than guessing.
  Parked until requested.
- [ ] **Analyze and report from a saved run.** Load the framework's result JSON
  and build views and analyses without rerunning models; make clear which
  views require per-evaluation records rather than just summaries. Deferred.
- [ ] **Integrated PEARL v4 study.** Future application of the framework, not
  a core feature. Keep the local hull–propulsion pilot and its data out of the
  framework snapshot.
