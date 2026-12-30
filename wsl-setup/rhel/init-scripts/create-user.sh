#!/bin/bash
# =============================================================================
# Create or converge default user with wheel + NOPASSWD sudo
# Usage: bash create-user.sh [username]
# =============================================================================

. "$(dirname "$0")/common.sh"

main() {
    check_root

    local username="${1:-${CREATE_USER:-admin_dannis}}"

    if id "$username" &>/dev/null; then
        log "User $username exists; ensuring wheel group membership"
        usermod -aG wheel "$username" || error_exit "Failed to add $username to wheel"
    else
        log "Creating user $username..."
        useradd -m -c "Admin Dannis" -s /bin/bash -G wheel "$username" || error_exit "Failed to create user $username"
    fi

    echo '%wheel ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/wheel-nopasswd
    chmod 0440 /etc/sudoers.d/wheel-nopasswd

    log "User $username configured (wheel + NOPASSWD)"
}

main "$@"
