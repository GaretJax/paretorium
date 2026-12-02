# Install Paretorium

Paretorium requires **Python 3.13 or newer**. It is available on
[PyPI](https://pypi.org/project/paretorium/). You do not need to clone the
repository to use it.

## Install in a local environment

Create and activate a virtual environment in your project folder. If
`python` on your machine points to an older interpreter, use Python 3.13
or newer to create the environment.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install paretorium
python -m paretorium --help
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` instead.
The core install has no third-party runtime dependencies.

## Add optional features

| Extra | Install when you need |
| --- | --- |
| `visualization` | Charts, atlases, reports, and interactive output in Colab. |
| `notebook` | Local Jupyter setup. Installs IPython and includes `visualization`. |
| `excel` | Excel workbooks for architectural importance results. CSV doesn't require it. |
| `propulsion` | The optional SciPy-based static thrust allocation helper. |

For example, install notebook support and Excel export in the same
environment:

```bash
python -m pip install "paretorium[notebook,excel]"
```

In Colab, use `%pip install "paretorium[visualization]"` in a code cell.
Colab supplies its own pinned IPython; the `notebook` extra can replace
it with an incompatible version. See [the Colab tutorial](colab.md) for
a complete notebook and reset instructions.

## Download the examples

Download the [workshop and satellite examples](downloads/paretorium-examples.zip)
and extract them into a new project folder. Run tutorial commands from
that folder, which should contain `studies/`. These example modules and
report scripts are not part of the PyPI package. If you already have a
source checkout, you can run the same commands from its root instead.

Start with [Run your first trade study](example.md) or
[Create your first tradespace](visualization-tutorial.md).
