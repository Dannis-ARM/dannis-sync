#!/bin/bash
# =============================================================================
# Configure /etc/wsl.conf (systemd, interop, default user) and podman unit
# =============================================================================

. "$(dirname "$0")/common.sh"

WSL_CONF="/etc/wsl.conf"
SHARED_MOUNT_UNIT="/etc/systemd/system/wsl-shared-mount.service"

configure_wsl_conf() {
    local target_user="${TARGET_USER:-admin_dannis}"
    local desired
    desired=$(cat <<EOF
[boot]
systemd=true

[interop]
enabled = true
appendWindowsPath = false

[user]
default = ${target_user}
EOF
)

    WSL_CONF_CHANGED=false
    if [[ -f "$WSL_CONF" && "$(cat "$WSL_CONF")" == "$desired" ]]; then
        log "wsl.conf already up to date"
        return 0
    fi

    printf '%s\n' "$desired" > "$WSL_CONF" || error_exit "Failed to write $WSL_CONF"
    chmod 644 "$WSL_CONF" || error_exit "Failed to chmod $WSL_CONF"
    WSL_CONF_CHANGED=true
    log "wsl.conf updated (systemd=true, appendWindowsPath=false, default=${target_user})"
}

configure_shared_mount_unit() {
    local desired
    desired=$(cat <<'EOF'
[Unit]
Description=Make root mount shared for rootless podman
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/usr/bin/mount --make-rshared /
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
)

    if [[ -f "$SHARED_MOUNT_UNIT" && "$(cat "$SHARED_MOUNT_UNIT")" == "$desired" ]]; then
        log "shared mount unit already up to date"
        return 0
    fi

    printf '%s\n' "$desired" > "$SHARED_MOUNT_UNIT" || error_exit "Failed to write $SHARED_MOUNT_UNIT"
    chmod 644 "$SHARED_MOUNT_UNIT" || error_exit "Failed to chmod $SHARED_MOUNT_UNIT"
    log "shared mount unit written to $SHARED_MOUNT_UNIT"
}

main() {
    log "Configuring WSL..."

    check_root
    configure_wsl_conf
    configure_shared_mount_unit

    echo "WSL_CONF_CHANGED=${WSL_CONF_CHANGED}"
}

main "$@"
