"""``spatial-project`` command line: etl | build-site | serve."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _etl(args: argparse.Namespace) -> int:
    from spatial_project.config import load_settings
    from spatial_project.pipeline.run import run
    from spatial_project.provenance.models import Registry

    s = load_settings()
    nodes = [n.strip() for n in args.nodes.split(",") if n.strip()] if args.nodes else None
    for name, value in run(s, Registry.load(s.sources_file), nodes).items():
        print(f"{name}: {value!r}"[:300])
    return 0


def _build_site(args: argparse.Namespace) -> int:
    from spatial_project.config import find_root
    from spatial_project.site.build import BuildError, build_site

    try:
        result = build_site(
            find_root(), out=Path(args.out) if args.out else None, strict=args.strict
        )
    except BuildError as exc:
        print(f"build-site failed:\n{exc}", file=sys.stderr)
        return 1
    print(result.summary())
    return 0


def _serve(args: argparse.Namespace) -> int:  # pragma: no cover - blocking server loop
    from spatial_project.config import find_root
    from spatial_project.site.build import serve

    serve(find_root() / "site", port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spatial-project", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("etl", help="run the pipeline (all outputs, or --nodes a,b)")
    p.add_argument("--nodes")
    p.set_defaults(func=_etl)
    p = sub.add_parser("build-site", help="build site/ from site_src/ and data/processed/")
    p.add_argument("--out")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=_build_site)
    p = sub.add_parser("serve", help="serve site/ on localhost")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=_serve)
    args = parser.parse_args(argv)
    return int(args.func(args))
