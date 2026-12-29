#!/bin/bash
# =============================================================================
# Apply repo-managed dotfiles for the target user (repo is source of truth)
# =============================================================================

. "$(dirname "$0")/common.sh"

main() {
    check_root

    local target_user="${TARGET_USER:-admin_dannis}"
    local stage_dir="${STAGE_DIR:-/tmp/wsl-setup-stage}"
    local user_home
    user_home=$(getent passwd "$target_user" | cut -d: -f6)
    if [[ -z "$user_home" || ! -d "$user_home" ]]; then
        error_exit "Home directory not found for user $target_user"
    fi

    local scripts=(".bashrc-init.sh" ".vimrc-init.sh" ".tmux-init.sh" ".gitconfig-init.sh")
    for script in "${scripts[@]}"; do
        local script_path="$stage_dir/dotfiles/$script"
        if [[ ! -f "$script_path" ]]; then
            error_exit "Staged dotfile script not found: $script_path"
        fi
        log "Applying $script for $target_user..."
        runuser -u "$target_user" -- bash -c 'cd "$1" && bash "$2"' _ "$user_home" "$script_path" \
            || error_exit "Failed to apply $script for $target_user"
    done

    if ! runuser -u "$target_user" -- bash -c 'command -v code >/dev/null 2>&1'; then
        warn "code not found in WSL; git difftool (vscode) will not work until VS Code Remote-WSL is connected"
    fi

    log "Dotfiles applied for $target_user"
}

main "$@"
