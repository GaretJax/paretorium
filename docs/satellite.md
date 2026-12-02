# Review a satellite tradespace

This synthetic Earth-observation study is a larger example than the
[workshop backup study](example.md). Its choices and equations are
illustrative; they are not mission design guidance or coursework data.
If you haven't built a chart yet, start with
[Create your first tradespace](visualization-tutorial.md).

Open the [interactive HTML report](downloads/examples/satellite/report.html)
or the [paginated PDF](downloads/examples/satellite/report.pdf) to follow
along. The published reports use 128 samples per compatible design and
scenario, with seed 42.

To reproduce them, get the [downloadable examples](install.md#download-the-examples),
then run these commands from the folder containing `studies/`:

```bash
python -m pip install "paretorium[visualization]"
python -m studies.visualize_satellite
```

Open `runs/satellite-review/report.html` in a browser, then open
`runs/satellite-review/report.pdf` to see the same report paginated
for print. You can set `--out`, `--samples`, or `--seed`. Pass `--intervals`
to add capped p05–p95 outcome bars to the **metric comparison grid** in
both outputs. The other tradespaces remain free of these bars.

## Read the review

Start with the nominal cost–area chart shown below. Find the dashed
3,000 km²/day limit, then follow the Pareto front to see where higher
cost buys more median coverage. In the HTML report, hover on one of
those points and look up the same design ID in the table.

![Nominal satellite cost versus delivered area. A short Pareto front connects eligible designs above the shaded area limit.](images/visualization/satellite-nominal.svg)

1. **Start with Nominal operations.** Five decisions cover the imager,
   orbit, solar array, radio, and recorder. There are 72 combinations.
   Two interface rules reject 27, leaving 45 architectures to evaluate.
   A gray dot is different from a rejected combination: it was evaluated,
   but met the launch mass, power margin, and delivered area limits
   together in fewer than 90% of samples. At least 3,000 km²/day must
   be delivered in a draw for it to pass the area limit. Hover over a
   design or check the table to see how often each limit failed.
2. **Compare two views of the same concepts.** The cost–area chart shows
   how much spending buys wider delivered coverage. The resolution–area
   chart instead asks how much coverage you trade away for finer ground
   detail. A concept can belong to one front but not the other because
   each uses just its two displayed objectives. The table lists the
   short design IDs, configurations, point estimates, and feasibility
   rates behind the cost–area chart. In HTML, sort by **Mission cost**
   or filter the **Comparison status** column for `Pareto` to find the
   front's designs in the table.
3. **Switch to Constrained operations.** The architectures don't change;
   there is less daily contact time and less available power. Hover over
   dots or find the same design ID in the tables to compare the modeled
   consequences.
4. **Explore decisions.** In HTML, use **Color by** to switch between
   imager, array, orbit, radio, and recorder. The next plot colors by
   the imager–array combination and highlights the wide-imager subset
   with its own front. The benchmark diamond is not a candidate.
   The utopia star points toward the preferred corner on each
   concept-level tradespace.
5. **Look at the Monte Carlo outcomes.** Compare power margin versus
   delivered area for three selected concepts. The box plots use the
   same metric scales as the scatterplot. The joint outcome comparison
   shows the two wide-imager designs on shared scales, with matching
   histogram bins and estimated joint probability contours where supported.
   Negative power margin and delivered area below 3,000 km²/day are
   shaded. The utopia star marks the upper-right corner because higher
   power margin and more delivered area are preferred here.
   Power margin remains a limit, not a Pareto objective in the study.
6. **Measure architectural importance.** For nominal delivered area,
   the report compares first-order decision effects, per-option
   statistics, and pairwise remainders. Each evaluated design gets equal
   weight. A negative pair remainder can indicate overlapping associations;
   it is not evidence that the decisions have a harmful interaction.
7. **Compare stakeholder utilities.** The SAU curves show how coverage,
   ground resolution, and power margin map to scores from zero to one.
   Delivered area scores zero through 3,000 km²/day and rises linearly
   to full utility at 15,000 km²/day. Exactly 3,000 km²/day meets the
   hard area limit even though it scores zero. The power-margin score uses a smooth PCHIP curve through 0 at 0 W,
   0.6 at 10 W, and 1 at 30 W. The dashed rule and shading mark the
   unchanged hard limit at 0 W, just like the Monte Carlo plots.
   Two ordinary models combine those scores for each draw: science
   emphasizes coverage and resolution, while operations emphasizes
   power margin. The cost–utility grid uses their mean scores for
   nominal operations. Both panels use the same cost and 0–1 score
   ranges. With `--intervals`, the capped bars show marginal p05–p95
   outcome ranges, not confidence intervals. Color shows mean power
   margin, point area shows mean coverage, and shape shows comparison
   status. Follow `D-035` and `D-071` from the outcome comparison by their
   visible labels. Utility scores do not replace the raw limits or the
   study's default Pareto objectives.
8. **Trace the model wiring.** In **Model wiring**, follow the parameters
   and hardware outputs into the imaging, power, and delivery models,
   then follow their outputs into the stakeholder score models. In the
   HTML report, scroll horizontally and hover over a box or connection
   to highlight its wiring. In the PDF, zoom in on the vector figure.
   Both scenarios share the same wiring. You can also
   [open the full-size DAG](images/visualization/satellite-model-dag.svg).
9. **Check the parameter atlas.** Orbital altitude has fixed values
   selected by the orbit decision. Contact time has two triangular
   densities. The cloud-free fraction uses a **scaled beta distribution**,
   bounded between 40% and 80%. The imagery data volume multiplier uses a
   **lognormal distribution** for the survey and wide imagers: it is always
   positive, with occasional high-volume scenes. The detail imager uses
   three discrete coding profiles instead. Its probabilities and the
   lognormal density share a value axis but are shown in separate panels.
   Available power also separates its uniform assumptions from the fixed
   scenario override.

On GitHub, [the study module](https://github.com/GaretJax/paretorium/blob/main/studies/example_satellite.py)
contains the declarations, and [the visualization module](https://github.com/GaretJax/paretorium/blob/main/studies/visualize_satellite.py)
runs the study once and publishes the report in both formats. See
[Publish a study report](reports.md) to compose one for your own study.
