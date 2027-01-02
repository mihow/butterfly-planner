"""
Command-line interface for the application.

This module provides the main entry point for the CLI.
"""

from __future__ import annotations

import argparse
import http.server
import sys
from pathlib import Path

from butterfly_planner import __version__
from butterfly_planner.config import get_settings
from butterfly_planner.core import process_example
from butterfly_planner.datasources import osac
from butterfly_planner.flows.build import build_all
from butterfly_planner.flows.fetch import fetch_all
from butterfly_planner.refdb import build_database, load_tables, render_sources


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="butterfly-planner",
        description="GIS layers for butterfly abundance and species diversity forecasting",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug mode",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Example: 'run' command
    run_parser = subparsers.add_parser("run", help="Run the main process")
    run_parser.add_argument(
        "--name",
        type=str,
        default="example",
        help="Name for the example (default: example)",
    )

    # Example: 'info' command
    subparsers.add_parser("info", help="Show application info")

    # 'refresh' command - fetch data and build site
    subparsers.add_parser("refresh", help="Fetch data and build site")

    # 'serve' command - serve built site locally
    serve_parser = subparsers.add_parser("serve", help="Serve site locally")
    serve_parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port to serve on (default: api_port from settings)",
    )

    # 'refdb' command - reference database of sources, places, events and counts
    refdb_parser = subparsers.add_parser("refdb", help="Build the reference database or its docs")
    refdb_actions = refdb_parser.add_subparsers(dest="refdb_action", required=True)
    refdb_build = refdb_actions.add_parser("build", help="Build the SQLite file")
    refdb_build.add_argument(
        "--with-specimens",
        action="store_true",
        help="Also download the OSU specimen records (about 1 MB, CC BY-NC-SA)",
    )
    refdb_build.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Database path (default: <data_dir>/derived/reference.sqlite)",
    )
    refdb_docs = refdb_actions.add_parser("docs", help="Write docs/sources.md")
    refdb_docs.add_argument("--output", type=Path, default=Path("docs/sources.md"))

    return parser


def cmd_run(args: argparse.Namespace) -> int:
    """Handle the 'run' command."""
    settings = get_settings()
    if args.debug:
        print(f"Debug mode enabled. Settings: {settings}")

    result = process_example(args.name)
    if result.success:
        print(f"Success: {result.message}")
        return 0
    else:
        print(f"Error: {result.error}", file=sys.stderr)
        return 1


def cmd_info(_args: argparse.Namespace) -> int:
    """Handle the 'info' command."""
    settings = get_settings()
    print(f"Application: {settings.app_name}")
    print(f"Version: {__version__}")
    print(f"Environment: {settings.app_env}")
    print(f"Debug: {settings.debug}")
    return 0


def cmd_refresh(_args: argparse.Namespace) -> int:
    """Handle the 'refresh' command: fetch data then build site."""
    settings = get_settings()
    print(f"Fetching data for ({settings.lat}, {settings.lon})...")
    fetch_all(lat=settings.lat, lon=settings.lon)

    print("Building site...")
    build_all()

    print("Done.")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Handle the 'serve' command: serve the built site locally."""
    settings = get_settings()
    port = args.port if args.port is not None else settings.api_port
    site_dir = Path("site")

    if not site_dir.exists():
        print("No site directory found. Run 'butterfly-planner refresh' first.", file=sys.stderr)
        return 1

    handler = http.server.SimpleHTTPRequestHandler
    handler.directory = str(site_dir)

    with http.server.HTTPServer(("", port), handler) as server:
        print(f"Serving site on http://localhost:{port}/ (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")

    return 0


def cmd_refdb(args: argparse.Namespace) -> int:
    """Handle the 'refdb' command: build the reference database or its docs page."""
    tables = load_tables()
    if args.refdb_action == "docs":
        args.output.write_text(render_sources(tables.sources), encoding="utf-8")
        print(f"Wrote {args.output} ({len(tables.sources)} sources)")
        return 0

    data_dir = get_settings().data_dir
    specimens = []
    if args.with_specimens:
        archive = osac.fetch_archive(data_dir / "reference" / "osac-lepidoptera-2018.zip")
        specimens = osac.parse_archive(archive)
    output = args.output or data_dir / "derived" / "reference.sqlite"
    totals = build_database(output, tables, specimens)
    print(f"Built {output}")
    for table, rows in totals.items():
        print(f"  {table}: {rows}")
    return 0


def main() -> int:
    """Main entry point for the CLI."""
    parser = create_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    commands = {
        "run": cmd_run,
        "info": cmd_info,
        "refresh": cmd_refresh,
        "serve": cmd_serve,
        "refdb": cmd_refdb,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
