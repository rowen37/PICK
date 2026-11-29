"""Pipeline entry point: each step reads from data/ and writes back to data/."""
from __future__ import annotations

import argparse
import time

from . import config

# steps run in this order; `all` expands to the whole list. Siting models run before the
# distance matrix so that the k-means points are snapped and solved together with the sites;
# costs run before compare so that the comparison summary can quote the cost tables.
STEPS = ("study_area", "network", "sites", "demand", "locate", "distances", "validate", "costs", "compare")


def run_step(name: str, cfg: dict, session, force: bool) -> None:
    started = time.time()
    if name == "study_area":
        from . import study_area

        study_area.build_study_area(cfg, session)
    elif name == "network":
        from . import network

        network.build_network(cfg, session, force)
    elif name == "sites":
        from . import sites

        sites.build_sites(cfg, session, force)
    elif name == "demand":
        from . import demand

        demand.build_demand(cfg, session)
    elif name == "locate":
        from . import locate

        locate.build_ideal_points(cfg)
    elif name == "distances":
        from . import routing

        routing.build_distances(cfg)
    elif name == "validate":
        from . import validate

        validate.validate(cfg)
    elif name == "costs":
        from . import costs

        costs.build_costs(cfg, session)
    elif name == "compare":
        from . import locate

        locate.compare(cfg)
    else:
        raise NotImplementedError(f"step {name!r} is not wired up yet")
    config.note(f"{name} finished in {time.time() - started:.1f} s")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run PICK pipeline steps in order.")
    parser.add_argument("steps", nargs="*", default=["all"], help=f"any of {STEPS}, or 'all'")
    parser.add_argument("--force", action="store_true", help="re-download cached raw data")
    args = parser.parse_args(argv)
    steps = list(STEPS) if "all" in args.steps else args.steps
    unknown = [step for step in steps if step not in STEPS]
    if unknown:
        parser.error(f"unknown step(s): {unknown}")
    if "all" in args.steps and len(args.steps) > 1:
        parser.error("pass either 'all' or a list of steps")

    cfg = config.load_config()
    config.ensure_dirs(cfg)
    session = config.make_session(cfg["user_agent"])
    for step in steps:
        run_step(step, cfg, session, args.force)


if __name__ == "__main__":
    main()
