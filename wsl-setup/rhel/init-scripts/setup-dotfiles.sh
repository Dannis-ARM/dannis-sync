#!/bin/bash
# =============================================================================
# Apply repo-managed dotfiles for the target user (repo is source of truth)
# =============================================================================

. "$(dirname "$0")/common.sh"

GIT_INCLUDE_PATH="~/.config/git-configs/.gitconfig"

deploy_git_config() {
    local target_user="$1"
    local user_home="$2"
    local stage_dir="$3"

    local src="$stage_dir/dotfiles/.gitconfig"
    if [[ ! -f "$src" ]]; then
        error_exit "Staged Git config not found: $src"
    fi

    local config_dir="$user_home/.config/git-configs"
    local dst="$config_dir/.gitconfig"
    local changed=false

    install -d -o "$target_user" -g "$target_user" -m 755 "$config_dir"
    if [[ ! -f "$dst" ]] || ! cmp -s "$src" "$dst"; then
        install -o "$target_user" -g "$target_user" -m 644 "$src" "$dst"
        changed=true
        log "Deployed shared Git config to $dst"
    fi

    local current
    current=$(runuser -u "$target_user" -- env HOME="$user_home" \
        git config --global --get-all include.path 2>/dev/null || true)
    if [[ "$current" != "$GIT_INCLUDE_PATH" ]]; then
        runuser -u "$target_user" -- env HOME="$user_home" \
            git config --global --replace-all include.path "$GIT_INCLUDE_PATH" \
            || error_exit "Failed to set include.path for $target_user"
        changed=true
        log "Registered Git include.path: $GIT_INCLUDE_PATH"
    fi

    if [[ "$changed" == true ]]; then
        log "Git config deployed for $target_user"
    else
        log "Git config already up to date for $target_user"
    fi
}

configure_xdg_runtime_dir() {
    local target_user="$1"
    local user_home="$2"
    local bashrc="$user_home/.bashrc"
    local line='[ -d "/run/user/$(id -u)" ] && export XDG_RUNTIME_DIR="/run/user/$(id -u)"'

    if grep -qF "$line" "$bashrc" 2>/dev/null; then
        log "XDG_RUNTIME_DIR already configured in $bashrc"
        return 0
    fi

    printf '\n# systemd user bus for non-login shells\n%s\n' "$line" \
        | runuser -u "$target_user" -- tee -a "$bashrc" >/dev/null \
        || error_exit "Failed to update $bashrc with XDG_RUNTIME_DIR"
    log "Configured XDG_RUNTIME_DIR in $bashrc"
}

main() {
    check_root

    local target_user="${TARGET_USER:-admin_dannis}"
    local stage_dir="${STAGE_DIR:-/tmp/wsl-setup-stage}"
    local user_home
    user_home=$(getent passwd "$target_user" | cut -d: -f6)
    if [[ -z "$user_home" || ! -d "$user_home" ]]; then
        error_exit "Home directory not found for user $target_user"
    fi

    local scripts=(".bashrc-init.sh" ".vimrc-init.sh" ".tmux-init.sh")
    for script in "${scripts[@]}"; do
        local script_path="$stage_dir/dotfiles/$script"
        if [[ ! -f "$script_path" ]]; then
            error_exit "Staged dotfile script not found: $script_path"
        fi
        log "Applying $script for $target_user..."
        runuser -u "$target_user" -- bash -c 'cd "$1" && bash "$2"' _ "$user_home" "$script_path" \
            || error_exit "Failed to apply $script for $target_user"
    done

    configure_xdg_runtime_dir "$target_user" "$user_home"
    deploy_git_config "$target_user" "$user_home" "$stage_dir"

    if ! runuser -u "$target_user" -- bash -c 'command -v code >/dev/null 2>&1'; then
        warn "code not found in WSL; git difftool (vscode) will not work until VS Code Remote-WSL is connected"
    fi

    log "Dotfiles applied for $target_user"
}

main "$@"
