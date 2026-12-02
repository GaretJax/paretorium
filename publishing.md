# Publish Paretorium to PyPI

The [release workflow](.github/workflows/release.yml) builds and checks the
wheel and source distribution before publishing. Only the publishing job
can request a GitHub OIDC token. It uses PyPI Trusted Publishing, so no
PyPI API token belongs in GitHub Secrets.

## Configure once

1. In GitHub, go to **Settings → Environments → pypi**. Under deployment
   branches and tags, choose **Selected branches and tags** and allow tags
   matching `v*` only. Add a required reviewer if your plan supports it
   and you want a manual approval gate for each upload.
2. In PyPI, open [your Publishing settings](https://pypi.org/manage/account/publishing/)
   and add a **pending publisher** if `paretorium` has never been published.
   If the project already exists, add the publisher in its **Publishing**
   tab instead. Use these exact values:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `paretorium` |
   | GitHub owner | `GaretJax` |
   | Repository | `paretorium` |
   | Workflow filename | `release.yml` |
   | Environment | `pypi` |

   A pending publisher does not reserve the name. PyPI creates the project
   on the first successful upload. See the [PyPI setup guide](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).
3. In GitHub **Actions → PyPI release**, run the workflow manually from
   `main` to check the build and download its artifacts. Manual runs never
   publish to PyPI.

## Release a version

Update the version in `pyproject.toml`, run `uv lock`, and merge the change
into `main`. Tag that reviewed commit with `v` followed by the exact package
version. Push just the tag to trigger a release:

```bash
git fetch origin main
version=$(git show origin/main:pyproject.toml | python -c 'import sys, tomllib; print(tomllib.loads(sys.stdin.read())["project"]["version"])')
git tag -a "v$version" origin/main -m "Paretorium $version"
git push origin "refs/tags/v$version"
```

Watch **Actions → PyPI release**. The release job publishes the same files
that passed the build checks. Then verify the project on
[PyPI](https://pypi.org/project/paretorium/) and test from a clean Python
3.13+ environment:

```bash
python -m pip install "paretorium[notebook]==$version"
python -m paretorium --help
```

PyPI does not allow replacing an uploaded file. Use a new version for
any corrections after publishing.
