#!/bin/bash
# =============================================================================
# Install xtool for the target user: AppImage, Podman image and launcher.
# All downloads and image pulls go through clashon (no registry mirrors).
# =============================================================================

. "$(dirname "$0")/common.sh"

main() {
    check_root

    local target_user="${TARGET_USER:-admin_dannis}"
    local stage_dir="${STAGE_DIR:-/tmp/wsl-setup-stage}"
    local xtool_version="${XTOOL_VERSION:?XTOOL_VERSION is required}"
    local image="localhost/xtool:${xtool_version}"

    local user_home user_uid
    user_home=$(getent passwd "$target_user" | cut -d: -f6)
    if [[ -z "$user_home" || ! -d "$user_home" ]]; then
        error_exit "Home directory not found for user $target_user"
    fi
    user_uid=$(id -u "$target_user")

    if [[ -f /usr/local/bin/clash-proxy.sh ]]; then
        . /usr/local/bin/clash-proxy.sh
    else
        error_exit "clashon/clashoff not found at /usr/local/bin/clash-proxy.sh"
    fi

    # Only probe the proxy when a download or image build is actually needed
    local proxy_ready=false
    ensure_proxy() {
        if [[ "$proxy_ready" == true ]]; then
            return 0
        fi
        clashon || error_exit "Proxy check failed; fix Clash/network and re-run."
        proxy_ready=true
    }

    run_user() {
        runuser -u "$target_user" -- env \
            HOME="$user_home" \
            XDG_RUNTIME_DIR="/run/user/$user_uid" \
            HTTP_PROXY="${HTTP_PROXY:-}" HTTPS_PROXY="${HTTPS_PROXY:-}" \
            http_proxy="${http_proxy:-}" https_proxy="${https_proxy:-}" \
            NO_PROXY="${NO_PROXY:-}" no_proxy="${no_proxy:-}" \
            PATH="$user_home/.local/bin:/usr/local/bin:/usr/bin:/bin" \
            "$@"
    }

    local containerfile="$stage_dir/xtool/Containerfile"
    local launcher_src="$stage_dir/xtool/xtool"
    [[ -f "$containerfile" ]] || error_exit "Staged Containerfile not found: $containerfile"
    [[ -f "$launcher_src" ]] || error_exit "Staged xtool launcher not found: $launcher_src"

    # Drop the legacy registry mirror config previously installed by ios-setup
    local registries_conf="$user_home/.config/containers/registries.conf"
    if [[ -f "$registries_conf" ]] \
        && grep -Eq 'docker\.m\.daocloud\.io|docker\.1ms\.run' "$registries_conf"; then
        run_user rm -f "$registries_conf" || error_exit "Failed to remove legacy $registries_conf"
        log "Removed legacy mirror registries.conf (podman now pulls through clashon)"
    fi

    # 1. AppImage (versioned via marker file)
    local data_dir="$user_home/.local/share/xtool"
    local appimage="$data_dir/xtool.AppImage"
    local version_file="$data_dir/xtool.version"
    local installed_version=""
    [[ -f "$version_file" ]] && installed_version=$(cat "$version_file")

    if [[ ! -f "$appimage" || "$installed_version" != "$xtool_version" ]]; then
        ensure_proxy
        log "Downloading xtool $xtool_version AppImage..."
        run_user bash -c '
            set -euo pipefail
            data_dir="$1" url="$2" version="$3"
            mkdir -p "$data_dir"
            tmp="$(mktemp "$data_dir/xtool.AppImage.XXXXXX")"
            trap "rm -f \"$tmp\"" EXIT
            curl -fsSL --retry 3 --retry-delay 2 "$url" -o "$tmp"
            chmod 755 "$tmp"
            mv "$tmp" "$data_dir/xtool.AppImage"
            printf "%s\n" "$version" > "$data_dir/xtool.version"
        ' _ "$data_dir" \
            "https://github.com/xtool-org/xtool/releases/download/${xtool_version}/xtool-x86_64.AppImage" \
            "$xtool_version" || error_exit "Failed to download xtool $xtool_version"
        log "Installed xtool AppImage $xtool_version"
    else
        log "xtool AppImage $xtool_version already installed"
    fi

    # 2. Minimal Podman image (pulled/built through clashon)
    if ! run_user podman image exists "$image"; then
        ensure_proxy
        log "Building container image $image..."
        run_user podman build -t "$image" -f "$containerfile" "$(dirname "$containerfile")" \
            || error_exit "Failed to build $image"
    else
        log "Container image $image already exists"
    fi

    # 3. Launcher script with the pinned image tag
    local launcher="$user_home/.local/bin/xtool"
    local desired_launcher
    desired_launcher=$(sed "s|^IMAGE=.*|IMAGE=${image}|" "$launcher_src")
    if [[ ! -f "$launcher" || -L "$launcher" || "$(cat "$launcher")" != "$desired_launcher" ]]; then
        run_user mkdir -p "$user_home/.local/bin" || error_exit "Failed to create ~/.local/bin"
        [[ -e "$launcher" || -L "$launcher" ]] && run_user rm -f "$launcher"
        printf '%s\n' "$desired_launcher" | run_user tee "$launcher" >/dev/null \
            || error_exit "Failed to write $launcher"
        run_user chmod 755 "$launcher" || error_exit "Failed to chmod $launcher"
        log "Installed xtool launcher at $launcher"
    else
        log "xtool launcher already up to date"
    fi

    # 4. Verify (run from $HOME so the launcher does not bind-mount an unrelated cwd)
    local actual_version
    actual_version=$(run_user bash -c 'cd "$HOME" && "$HOME/.local/bin/xtool" --version' 2>/dev/null \
        | awk '{print $NF}' || true)
    actual_version="${actual_version#v}"
    [[ "$actual_version" == "${xtool_version#v}" ]] \
        || error_exit "xtool version mismatch (expected $xtool_version, got '${actual_version:-none}')"
    log "xtool verified: $actual_version"
}

main "$@"
