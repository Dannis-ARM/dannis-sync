#!/usr/bin/env python3
"""Set the default WSL distro."""
import argparse
import sys

from wsl_common import DEFAULT_DISTRO, default_distro, run


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Set the default WSL distro.")
    parser.add_argument("--distro-name", default=DEFAULT_DISTRO)
    args = parser.parse_args(argv)

    print(f"event=wsl_set_default_start distro={args.distro_name}")
    try:
        if default_distro() == args.distro_name:
            print(f"event=wsl_set_default_unchanged distro={args.distro_name}")
            return 0
        run(["wsl", "--set-default", args.distro_name])
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"event=wsl_set_default_complete distro={args.distro_name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
