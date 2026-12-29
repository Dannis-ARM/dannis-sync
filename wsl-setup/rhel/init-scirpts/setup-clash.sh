#!/bin/bash
# =============================================================================
# Install clashon/clashoff for WSL mirrored networking (127.0.0.1:7890 only)
# =============================================================================

. "$(dirname "$0")/common.sh"

CLASH_FUNC_PATH="/usr/local/bin/clash-proxy.sh"

install_clash_functions() {
    log "Installing clashon/clashoff to $CLASH_FUNC_PATH..."

    local desired
    desired=$(cat <<'FUNC_EOF'
# clashon/clashoff for WSL mirrored networking (source this file)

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

    if ! curl -fsS --connect-timeout 5 --max-time 20 -x "$proxy" -o /dev/null https://dl.rockylinux.org/pub/rocky/; then
        echo "Error: cannot reach Rocky mirror through $proxy." >&2
        echo "Check that Clash is running on Windows port 7890 and WSL uses mirrored networking." >&2
        return 1
    fi
    if ! curl -fsS --connect-timeout 5 --max-time 20 -x "$proxy" -o /dev/null https://registry.npmjs.org/; then
        echo "Error: cannot reach npm registry through $proxy." >&2
        echo "Check that Clash is running on Windows port 7890 and WSL uses mirrored networking." >&2
        return 1
    fi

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
FUNC_EOF
)

    if [[ -f "$CLASH_FUNC_PATH" && "$(cat "$CLASH_FUNC_PATH")" == "$desired" ]]; then
        log "clashon/clashoff already up to date"
    else
        printf '%s\n' "$desired" > "$CLASH_FUNC_PATH"
        chmod 755 "$CLASH_FUNC_PATH"
        log "clashon/clashoff installed"
    fi
}

ensure_source_line() {
    local bashrc="$1"
    local owner="${2:-}"
    local desired_line="[ -f $CLASH_FUNC_PATH ] && . $CLASH_FUNC_PATH"

    if grep -qxF "$desired_line" "$bashrc" 2>/dev/null; then
        return 0
    fi
    printf '%s\n' "$desired_line" >> "$bashrc"
    log "Added source line to $bashrc"
    if [[ -n "$owner" ]]; then
        chown "$owner:$owner" "$bashrc"
    fi
}

configure_bashrc() {
    local target_user="${TARGET_USER:-admin_dannis}"
    local user_home
    user_home=$(getent passwd "$target_user" | cut -d: -f6)
    if [[ -z "$user_home" || ! -d "$user_home" ]]; then
        error_exit "Home directory not found for user $target_user"
    fi

    local user_bashrc="$user_home/.bashrc"
    touch "$user_bashrc"
    ensure_source_line "$user_bashrc" "$target_user"

    mkdir -p /etc/skel
    touch /etc/skel/.bashrc
    ensure_source_line /etc/skel/.bashrc
}

main() {
    log "Starting Clash proxy setup..."

    check_root
    install_clash_functions
    configure_bashrc

    log "clashon/clashoff installed (mirrored 127.0.0.1:7890)"
}

main "$@"
