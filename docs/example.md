# Run your first trade study

In this tutorial, you’ll compare battery and charger combinations for two workshop outage durations. You’ll validate the study and read its feasibility results.

## 1. Validate the example

[Install Paretorium and download the examples](install.md). Run the
following from the folder containing `studies/`:

```bash
python -m paretorium studies.example_backup --check
```

Expect `Validated workshop_backup`. The runner checked the model inputs and dependencies for each compatible concept without drawing samples.

## 2. Run the study

```bash
python -m paretorium studies.example_backup \
  --samples 100 --seed 42 --summary-only --out runs/example-backup.json
```

Open `runs/example-backup.json`. Under `rejected`, find the large battery with the basic charger. Under `summaries`, find the three compatible concepts evaluated in each of the two outage scenarios. Compare the `feasibility_rate` for the small battery with the regulated charger between `short_outage` and `long_outage`: it meets the reserve limit in fewer long-outage samples.

## 3. Find the declarations

In the source below, find the `charger_rating` rule and the two `Scenario` declarations. They are where the rejection and the two durations came from. When you’re ready to write your own module, follow [Author a study](authoring.md). To see this run as a chart and a table,
continue to [Create your first tradespace](visualization-tutorial.md).

```python
--8<-- "studies/example_backup.py"
```
