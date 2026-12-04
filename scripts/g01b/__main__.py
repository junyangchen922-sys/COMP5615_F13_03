"""Run from repository root: python -m scripts.g01b --help."""

import argparse
from pathlib import Path

from .client import generate, preflight, resume_downloads
from .common import HERE, read
from .prepare import prepare
from .trace import trace_download, trace_image


def main():
    p = argparse.ArgumentParser(
        description="G01-B isolated free-only image-edit and true-vector experiment"
    )
    sub = p.add_subparsers(dest="action", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--cases", type=Path, default=HERE / "cases.json")
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--config", type=Path, default=HERE / "config.json")
    a.add_argument("--prompt", type=Path, default=HERE / "prompt.txt")
    a = sub.add_parser("preflight")
    a.add_argument("--confirmation", type=Path)
    a.add_argument("--config", type=Path, default=HERE / "config.json")
    a = sub.add_parser("generate")
    a.add_argument("--prepared", type=Path, required=True)
    a.add_argument("--confirmation", type=Path, required=True)
    a = sub.add_parser("resume-download")
    a.add_argument("--request", type=Path, required=True)
    a = sub.add_parser("trace")
    a.add_argument("--request", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    a = sub.add_parser(
        "trace-control", help="Offline tracer control, explicitly NOT a generated candidate"
    )
    a.add_argument("--image", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        if args.action == "prepare":
            for case in read(args.cases)["cases"]:
                prepare(case, args.output / case["id"], args.config, args.prompt)
                print(case["id"], "prepared locally; not generated")
        elif args.action == "preflight":
            preflight(read(args.config), args.confirmation)
            print("Local prerequisites confirmed; account entitlement is not independently queried")
        elif args.action == "generate":
            result = generate(args.prepared, args.confirmation)
            print(result, read(result / "state.json")["status"])
        elif args.action == "resume-download":
            print(resume_downloads(args.request)["status"])
        elif args.action == "trace":
            print(trace_download(args.request, args.output)["status"])
        elif args.action == "trace-control":
            config = read(HERE / "config.json")
            r = trace_image(
                args.image,
                args.output,
                config["trace"],
                {"origin": "offline_existing_renderer_control_NOT_generated"},
            )
            print(r["status"], "offline control, not API evidence")
    except (ValueError, RuntimeError, FileExistsError) as e:
        # These application exceptions have controlled messages, never transport bodies.
        p.exit(2, str(e) + "\n")


if __name__ == "__main__":
    main()
