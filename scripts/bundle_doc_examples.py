"""Package the public synthetic studies for the documentation download."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = (
    "LICENSE",
    "studies/example_backup.py",
    "studies/example_satellite.py",
    "studies/visualize_backup.py",
    "studies/visualize_satellite.py",
)


def main() -> None:
    destination = _ROOT / "docs/downloads/paretorium-examples.zip"
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for name in _EXAMPLES:
            archive.writestr(
                ZipInfo(name),
                (_ROOT / name).read_bytes(),
                ZIP_DEFLATED,
            )


if __name__ == "__main__":
    main()
