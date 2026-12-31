#!/usr/bin/env python3
"""Install clashon/clashoff for WSL mirrored networking (127.0.0.1:7890 only)."""

import sys
from pathlib import Path

from common import (
    CLASH_PROXY_SCRIPT,
    check_root,
    chown_user,
    ensure_line,
    load_target_user,
    log,
    write_if_changed,
)

CLASH_FUNC_CONTENT = """# clashon/clashoff for WSL mirrored networking (source this file)

_clash_proxy_url() {
    echo "http://127.0.0.1:7890"
}

clashon() {
    local proxy
    proxy=$(_clash_proxy_url)

    if ! command -v curl >/dev/null 2>&1; then
        echo "Error: curl is required for proxy check" >&2
        return 1
    fi

    local url
    for url in https://dl.rockylinux.org/pub/rocky/ https://registry.npmjs.org/; do
        if ! curl -fsS --connect-timeout 5 --max-time 20 -x "$proxy" -o /dev/null "$url"; then
            echo "Error: cannot reach $url through $proxy." >&2
            echo "Check that Clash is running on Windows port 7890 and WSL uses" \
                 "mirrored networking." >&2
            return 1
        fi
    done

    export HTTP_PROXY="$proxy"
    export HTTPS_PROXY="$proxy"
    export http_proxy="$proxy"
    export https_proxy="$proxy"
    export NO_PROXY="localhost,127.0.0.1,::1"
    export no_proxy="localhost,127.0.0.1,::1"
    echo "Proxy enabled: $proxy"
}

clashoff() {
    unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy NO_PROXY no_proxy
    echo "Proxy disabled"
}
"""


def main() -> int:
    log("Starting Clash proxy setup...")
    check_root()

    if write_if_changed(CLASH_PROXY_SCRIPT, CLASH_FUNC_CONTENT, 0o755):
        log("clashon/clashoff installed")
    else:
        log("clashon/clashoff already up to date")

    user = load_target_user()
    source_line = f"[ -f {CLASH_PROXY_SCRIPT} ] && . {CLASH_PROXY_SCRIPT}"

    bashrc = user.home / ".bashrc"
    bashrc.touch()
    if ensure_line(bashrc, source_line):
        chown_user(bashrc, user)
        log(f"Added source line to {bashrc}")

    skel_bashrc = Path("/etc/skel/.bashrc")
    skel_bashrc.parent.mkdir(parents=True, exist_ok=True)
    skel_bashrc.touch()
    ensure_line(skel_bashrc, source_line)

    log("clashon/clashoff installed (mirrored 127.0.0.1:7890)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
