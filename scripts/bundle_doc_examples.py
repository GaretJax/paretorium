"""Build the downloadable source and reports for the public examples."""

import subprocess
import sys
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

_ROOT = Path(__file__).resolve().parents[1]
_DOWNLOADS = _ROOT / "docs/downloads"
_EXAMPLES = {
    "workshop": ("studies/example_backup.py", "studies/visualize_backup.py"),
    "satellite": (
        "studies/example_satellite.py",
        "studies/visualize_satellite.py",
    ),
}


def _bundle_sources() -> None:
    files = [
        "LICENSE",
        *(name for pair in _EXAMPLES.values() for name in pair),
    ]
    destination = _DOWNLOADS / "paretorium-examples.zip"
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for name in files:
            archive.writestr(
                ZipInfo(name),
                (_ROOT / name).read_bytes(),
                ZIP_DEFLATED,
            )


def _publish_example(slug: str, source: str, visualization: str) -> None:
    destination = _DOWNLOADS / "examples" / slug
    destination.mkdir(parents=True, exist_ok=True)
    for name in (source, visualization):
        path = _ROOT / name
        copyfile(path, destination / path.name)
    module = visualization.removesuffix(".py").replace("/", ".")
    # Run each public CLI at its defaults; publish only the two reports.
    # The workshop CLI also writes individual charts that aren't needed here.
    with TemporaryDirectory(prefix=f"paretorium-{slug}-") as directory:
        subprocess.run(
            [sys.executable, "-m", module, "--out", directory],
            cwd=_ROOT,
            check=True,
        )
        for name in ("report.html", "report.pdf"):
            copyfile(Path(directory) / name, destination / name)


def main() -> None:
    _bundle_sources()
    for slug, (source, visualization) in _EXAMPLES.items():
        _publish_example(slug, source, visualization)


if __name__ == "__main__":
    main()
