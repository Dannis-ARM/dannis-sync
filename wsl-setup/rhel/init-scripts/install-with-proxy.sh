#!/bin/bash
# =============================================================================
# Install system packages with proxy enabled
# =============================================================================

. "$(dirname "$0")/common.sh"

enable_repos() {
    if ! rpm -q dnf-plugins-core &>/dev/null; then
        log "Installing dnf-plugins-core..."
        dnf install -y dnf-plugins-core || error_exit "Failed to install dnf-plugins-core."
    fi

    if ! dnf repolist enabled | grep -q "^crb"; then
        log "Enabling CRB repository..."
        dnf config-manager --set-enabled crb || error_exit "Failed to enable CRB repo."
    fi

    if ! rpm -q epel-release &>/dev/null; then
        log "Installing EPEL repository..."
        dnf install -y epel-release || error_exit "Failed to install EPEL."
    fi
}

install_tools() {
    local -r packages=(
        git curl jq tar zip unzip tmux vim-enhanced htop openssh-clients
        cronie podman podman-docker fuse-overlayfs
        dnf-plugins-core epel-release
    )
    local missing=()
    local pkg

    for pkg in "${packages[@]}"; do
        rpm -q --quiet "$pkg" || missing+=("$pkg")
    done

    if [[ ${#missing[@]} -eq 0 ]]; then
        log "System, network, and container tools already installed"
        return 0
    fi

    log "Installing missing packages: ${missing[*]}"
    dnf install -y "${missing[@]}" || error_exit "Failed to install packages."
}

config_system() {
    log "Configuring system timezone..."
    if [[ -d /run/systemd/system ]]; then
        timedatectl set-timezone Asia/Shanghai || warn "Failed to set timezone via timedatectl."
    else
        error_exit "systemd is not running; cannot configure services."
    fi

    log "Enabling crond..."
    systemctl enable --now crond || error_exit "Failed to enable/start crond."
    systemctl is-enabled --quiet crond || error_exit "crond is not enabled."
    systemctl is-active --quiet crond || error_exit "crond is not active."

    log "Enabling podman shared mount unit..."
    systemctl daemon-reload || error_exit "systemctl daemon-reload failed."
    systemctl enable --now wsl-shared-mount.service || error_exit "Failed to enable/start wsl-shared-mount.service."

    local propagation
    propagation=$(findmnt -no PROPAGATION / | tr -d '[:space:]')
    [[ "$propagation" == "shared" ]] || error_exit "Root mount propagation is '$propagation', expected 'shared'."
    log "Root mount propagation: $propagation"

    local target_user="${TARGET_USER:-admin_dannis}"
    if [[ "$(loginctl show-user "$target_user" -p Linger --value 2>/dev/null || true)" == "yes" ]]; then
        log "Linger already enabled for $target_user"
    else
        loginctl enable-linger "$target_user" || error_exit "Failed to enable linger for $target_user"
        log "Enabled linger for $target_user"
    fi
}

main() {
    check_root

    if [[ -f /usr/local/bin/clash-proxy.sh ]]; then
        . /usr/local/bin/clash-proxy.sh
        clashon || error_exit "Proxy check failed; fix Clash/network and re-run."
    else
        error_exit "clashon/clashoff not found at /usr/local/bin/clash-proxy.sh"
    fi

    log "Starting system initialization..."
    enable_repos
    install_tools
    config_system
    log "System initialization completed successfully!"
}

main "$@"
