# How evaluation works

Architecture choices, scenarios, and uncertain inputs represent different things. A concept fixes a combination of choices. A scenario specifies operating conditions. A sample represents one possible set of numeric inputs within that scenario. Keeping these separate avoids mixing incompatible architectures, operating conditions, and performance outcomes in the same distribution.

## Uncertainty and comparisons

- Use a number for a constant. Built-ins are `Uniform`, `Triangular`, `Lognormal` (arithmetic mean and coefficient of variation), `Discrete`, scaled `Beta`, and `Binomial`. Custom distributions implement `sample(rng: random.Random)` and return a finite number.
- Samples are reproducible for the same study, Python version, and seed, provided your functions use only their inputs and the supplied RNG. The stream for each parameter is keyed by seed, scenario ID, and sample index, so changing model order does not change a draw and concepts see paired draws for shared uncertainty. Different parameter IDs have independent streams; this is not a correlation model.
- Every evaluation retains the inputs sampled, model outputs, metric values, and limit violations. Incompatible concepts retain their rule IDs and reasons and are not sampled. A bad output, missing input, or model exception is an error with context, not a failed limit. The framework does not silently replace or discard failed samples.
- Summaries report mean and p05/p50/p95 by concept **within each scenario**. Feasibility rate is the fraction of samples meeting **all** declared limits. Pareto comparison uses only marked objectives and defaults to mean metrics for concepts with 100% sampled feasibility. `--statistic` and `--min-feasibility` change that comparison policy. Neither finite-sample feasibility nor a summary frontier is proof of reliability or robust dominance.
- CLI JSON includes rejects, summaries, Pareto IDs, and, by default, the raw samples. Use `--summary-only` to omit raw samples from the file. The CLI and `Study.run()` collect in memory; for large studies use `Study.iter_records()` and batch or stream to your own store. Preserve the study code and input revisions along with the run output.

See the [parameter reference](reference/parameters.md) for supported distributions and the [analysis reference](reference/analysis.md) for the comparison API.
