#!/bin/bash
# =============================================================================
# Install bun, OpenCode CLI, config and Matt Pocock skills for the target user
# =============================================================================

. "$(dirname "$0")/common.sh"

main() {
    check_root

    local target_user="${TARGET_USER:-admin_dannis}"
    local stage_dir="${STAGE_DIR:-/tmp/wsl-setup-stage}"
    local opencode_version="${OPENCODE_CLI_VERSION:?OPENCODE_CLI_VERSION is required}"
    local skills_version="${SKILLS_VERSION:?SKILLS_VERSION is required}"

    local user_home
    user_home=$(getent passwd "$target_user" | cut -d: -f6)
    if [[ -z "$user_home" || ! -d "$user_home" ]]; then
        error_exit "Home directory not found for user $target_user"
    fi

    if [[ -f /usr/local/bin/clash-proxy.sh ]]; then
        . /usr/local/bin/clash-proxy.sh
    else
        error_exit "clashon/clashoff not found at /usr/local/bin/clash-proxy.sh"
    fi

    # Only probe the proxy when a download is actually needed
    local proxy_ready=false
    ensure_proxy() {
        if [[ "$proxy_ready" == true ]]; then
            return 0
        fi
        clashon || error_exit "Proxy check failed; fix Clash/network and re-run."
        proxy_ready=true
    }

    local bun_bin="$user_home/.bun/bin"
    local local_bin="$user_home/.local/bin"

    run_user() {
        runuser -u "$target_user" -- env \
            HOME="$user_home" \
            HTTP_PROXY="${HTTP_PROXY:-}" HTTPS_PROXY="${HTTPS_PROXY:-}" \
            http_proxy="${http_proxy:-}" https_proxy="${https_proxy:-}" \
            NO_PROXY="${NO_PROXY:-}" no_proxy="${no_proxy:-}" \
            PATH="$local_bin:$bun_bin:/usr/local/bin:/usr/bin:/bin" \
            "$@"
    }

    # 1. bun
    if [[ ! -x "$bun_bin/bun" ]]; then
        ensure_proxy
        log "Installing bun for $target_user..."
        run_user bash -c 'curl -fsSL https://bun.sh/install | bash' \
            || error_exit "Failed to install bun for $target_user"
    else
        log "bun already installed"
    fi
    [[ -x "$bun_bin/bun" ]] || error_exit "bun not found at $bun_bin/bun after install"

    # 2. OpenCode CLI (version check executed as the target user, not root)
    # Install the single matching platform binary instead of the @opencode/cli wrapper:
    # bun installs every linux-x64 optionalDependency (glibc/musl/baseline variants),
    # downloading ~1 GB and taking 10+ minutes.
    local current_opencode=""
    if [[ -x "$bun_bin/opencode" ]]; then
        current_opencode=$(run_user "$bun_bin/opencode" --version 2>/dev/null | awk '{print $NF}' || true)
        current_opencode="${current_opencode#v}"
    fi
    if [[ "$current_opencode" == "${opencode_version#v}" ]]; then
        log "OpenCode CLI $opencode_version already installed"
    else
        local opencode_platform=""
        case "$(uname -s):$(uname -m)" in
            Linux:x86_64)
                if grep -qw avx2 /proc/cpuinfo 2>/dev/null; then
                    opencode_platform="linux-x64"
                else
                    opencode_platform="linux-x64-baseline"
                fi
                ;;
            Linux:aarch64)
                if ldd --version 2>&1 | grep -qi musl; then
                    opencode_platform="linux-arm64-musl"
                else
                    opencode_platform="linux-arm64"
                fi
                ;;
            *)
                error_exit "Unsupported platform for OpenCode CLI: $(uname -s) $(uname -m)"
                ;;
        esac

        ensure_proxy
        local opencode_pkg="@opencode/cli-$opencode_platform"
        local opencode_tarball
        opencode_tarball=$(curl -fsSL --retry 3 --retry-delay 2 \
            "https://registry.npmjs.org/${opencode_pkg//\//%2f}/$opencode_version" \
            | jq -r '.dist.tarball // empty')
        [[ -n "$opencode_tarball" ]] \
            || error_exit "Failed to resolve tarball for $opencode_pkg@$opencode_version"

        log "Installing OpenCode CLI $opencode_version ($opencode_platform)..."
        local opencode_tmp="$user_home/.cache/opencode-cli-install"
        run_user bash -c '
            set -euo pipefail
            tmp_dir="$1"
            tarball_url="$2"
            target="$3"
            rm -rf "$tmp_dir"
            mkdir -p "$tmp_dir" "$(dirname "$target")"
            curl -fsSL --retry 3 --retry-delay 2 "$tarball_url" -o "$tmp_dir/cli.tgz"
            tar -xzf "$tmp_dir/cli.tgz" -C "$tmp_dir"
            rm -f "$target" "$(dirname "$target")/opencode2"
            install -m 755 "$tmp_dir/package/bin/opencode" "$target"
            rm -rf "$tmp_dir"
        ' _ "$opencode_tmp" "$opencode_tarball" "$bun_bin/opencode" \
            || error_exit "Failed to install $opencode_pkg@$opencode_version"
    fi
    current_opencode=$(run_user "$bun_bin/opencode" --version 2>/dev/null | awk '{print $NF}' || true)
    current_opencode="${current_opencode#v}"
    [[ "$current_opencode" == "${opencode_version#v}" ]] \
        || error_exit "OpenCode CLI version mismatch (expected $opencode_version, got '$current_opencode')"
    log "OpenCode CLI verified: $current_opencode"

    # 3. OpenCode config (repo is source of truth, written as the target user)
    local cfg_dir="$user_home/.config/opencode"
    local cfg_target="$cfg_dir/opencode.jsonc"
    local cfg_source="$stage_dir/opencode/opencode.jsonc"
    [[ -f "$cfg_source" ]] || error_exit "Staged opencode.jsonc not found: $cfg_source"
    if [[ -f "$cfg_target" && ! -L "$cfg_target" ]] && cmp -s "$cfg_source" "$cfg_target"; then
        log "OpenCode config already up to date"
    else
        run_user mkdir -p "$cfg_dir" || error_exit "Failed to create $cfg_dir"
        run_user cp --remove-destination "$cfg_source" "$cfg_target" \
            || error_exit "Failed to write $cfg_target"
        log "OpenCode config updated"
    fi

    # 4. skills CLI (Node script; execute with bun since there is no system node)
    local current_skills=""
    if [[ -e "$bun_bin/skills" || -L "$bun_bin/skills" ]]; then
        current_skills=$(run_user "$bun_bin/bun" "$bun_bin/skills" --version 2>/dev/null | awk '{print $NF}' || true)
        current_skills="${current_skills#v}"
    fi
    if [[ "$current_skills" == "${skills_version#v}" ]]; then
        log "skills CLI $skills_version already installed"
    else
        ensure_proxy
        log "Installing skills CLI $skills_version..."
        run_user "$bun_bin/bun" install -g --trust "skills@$skills_version" \
            || error_exit "Failed to install skills@$skills_version"
    fi
    current_skills=$(run_user "$bun_bin/bun" "$bun_bin/skills" --version 2>/dev/null | awk '{print $NF}' || true)
    current_skills="${current_skills#v}"
    [[ "$current_skills" == "${skills_version#v}" ]] \
        || error_exit "skills CLI version mismatch (expected $skills_version, got '$current_skills')"
    log "skills CLI verified: $current_skills"

    # 5. Matt Pocock skills for OpenCode
    local skills_json
    skills_json=$(run_user "$bun_bin/bun" "$bun_bin/skills" list -g -a opencode --json) \
        || error_exit "Failed to list OpenCode skills"
    if run_user "$bun_bin/bun" -e '
        const { statSync } = require("node:fs");
        const entries = JSON.parse(await Bun.stdin.text())
            .filter(s => s.source === "mattpocock/skills");
        const ready = entries.length > 0 && entries.every(s =>
            s.status === "tracked" && s.agents?.includes("OpenCode") && s.path &&
            statSync(s.path + "/SKILL.md", { throwIfNoEntry: false })?.isFile());
        process.exit(ready ? 0 : 2);
    ' <<<"$skills_json"; then
        log "Matt Pocock skills already installed for OpenCode"
    elif [[ $? == 2 ]]; then
        ensure_proxy
        log "Installing Matt Pocock skills for OpenCode..."
        run_user "$bun_bin/bun" "$bun_bin/skills" add mattpocock/skills -a opencode -g -y \
            || error_exit "Failed to install Matt Pocock skills"
    else
        error_exit "Failed to inspect OpenCode skills"
    fi

    # 6. User-scoped `skills` wrapper (its shebang requires node, which is not installed)
    local skills_wrapper="$local_bin/skills"
    local wrapper_desired
    wrapper_desired=$(cat <<'EOF'
#!/bin/bash
exec "$HOME/.bun/bin/bun" "$HOME/.bun/bin/skills" "$@"
EOF
)
    if [[ ! -f "$skills_wrapper" || -L "$skills_wrapper" || "$(cat "$skills_wrapper")" != "$wrapper_desired" ]]; then
        run_user mkdir -p "$local_bin" || error_exit "Failed to create $local_bin"
        [[ -e "$skills_wrapper" || -L "$skills_wrapper" ]] && run_user rm -f "$skills_wrapper"
        printf '%s\n' "$wrapper_desired" | run_user tee "$skills_wrapper" >/dev/null \
            || error_exit "Failed to write $skills_wrapper"
        run_user chmod 755 "$skills_wrapper" || error_exit "Failed to chmod $skills_wrapper"
        log "Installed user skills wrapper at $skills_wrapper"
    fi

    # 7. Ensure ~/.local/bin and bun are on PATH (all edits done as the target user)
    local user_bashrc="$user_home/.bashrc"
    local new_path_line='export PATH="$HOME/.local/bin:$BUN_INSTALL/bin:$PATH"'
    local bashrc_old bashrc_new
    bashrc_old=$(cat "$user_bashrc" 2>/dev/null || true)
    bashrc_new="$bashrc_old"
    if ! grep -qF 'export BUN_INSTALL="$HOME/.bun"' <<<"$bashrc_new"; then
        bashrc_new+=$'\n# bun\nexport BUN_INSTALL="$HOME/.bun"'
    fi
    if grep -qE '^export PATH=.*\$BUN_INSTALL/bin' <<<"$bashrc_new"; then
        bashrc_new=$(sed "s|^export PATH=.*\\\$BUN_INSTALL/bin.*\$|$new_path_line|" <<<"$bashrc_new")
    else
        bashrc_new+=$'\n'"$new_path_line"
    fi
    if [[ "$bashrc_new" != "$bashrc_old" ]]; then
        printf '%s\n' "$bashrc_new" | run_user tee "$user_bashrc" >/dev/null \
            || error_exit "Failed to update $user_bashrc"
        log "Updated bun PATH in $user_bashrc"
    fi

    # 8. Systemd service so `opencode serve` auto-starts with WSL and listens on loopback
    local unit_name="opencode-serve.service"
    local unit_path="/etc/systemd/system/$unit_name"
    local user_group
    user_group=$(id -gn "$target_user")
    # Reject values that cannot be embedded safely in systemd directives
    [[ "$target_user" =~ ^[a-z_][a-z0-9_-]*$ ]] \
        || error_exit "Unsupported user name for systemd unit: $target_user"
    [[ "$user_group" =~ ^[a-z_][a-z0-9_-]*$ ]] \
        || error_exit "Unsupported group for systemd unit: $user_group"
    [[ "$user_home" =~ ^/[A-Za-z0-9._/-]+$ ]] \
        || error_exit "Unsupported home directory for systemd unit: $user_home"
    [[ "$bun_bin" =~ ^/[A-Za-z0-9._/-]+$ ]] \
        || error_exit "Unsupported bun path for systemd unit: $bun_bin"

    # Persist the server password so client sign-in survives service restarts
    local env_dir="/etc/opencode"
    local env_file="$env_dir/server.env"
    local env_changed=false
    local server_password=""
    if [[ -s "$env_file" ]]; then
        server_password=$(sed -n 's/^OPENCODE_PASSWORD=//p' "$env_file" | head -n 1)
        if [[ -z "$server_password" ]]; then
            server_password=$(sed -n 's/^OPENCODE_SERVER_PASSWORD=//p' "$env_file" | head -n 1)
        fi
        if [[ -n "$server_password" && ! "$server_password" =~ ^[A-Za-z0-9._~+/=-]+$ ]]; then
            warn "Ignoring invalid OpenCode server password in $env_file"
            server_password=""
        fi
    fi
    if [[ -z "$server_password" ]]; then
        server_password="${OPENCODE_PASSWORD_SECRET:-}"
        if [[ ! "$server_password" =~ ^[A-Za-z0-9._~+/=-]+$ ]]; then
            if [[ -n "$server_password" ]]; then
                warn "Ignoring invalid WSL_OPENCODE_SECRET value; generating a random password instead"
            else
                warn "WSL_OPENCODE_SECRET not available from bwsw; generating a random password instead"
            fi
            server_password=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')
            [[ -n "$server_password" ]] || error_exit "Failed to generate OpenCode server password"
            warn "Read the generated OpenCode server password from $env_file (sudo cat $env_file)"
        else
            log "Using OpenCode server password from Bitwarden secret WSL_OPENCODE_SECRET"
        fi
    fi
    local desired_env="OPENCODE_PASSWORD=$server_password"
    if [[ ! -f "$env_file" || "$(cat "$env_file")" != "$desired_env" ]]; then
        mkdir -p "$env_dir" || error_exit "Failed to create $env_dir"
        chmod 700 "$env_dir" || error_exit "Failed to chmod $env_dir"
        local env_tmp="$env_file.tmp"
        printf '%s\n' "$desired_env" > "$env_tmp" || error_exit "Failed to write $env_tmp"
        chmod 600 "$env_tmp" || error_exit "Failed to chmod $env_tmp"
        mv "$env_tmp" "$env_file" || error_exit "Failed to replace $env_file"
        env_changed=true
        log "Updated OpenCode server password file: $env_file"
    fi
    chmod 600 "$env_file" || error_exit "Failed to chmod $env_file"

    local unit_desired
    unit_desired=$(cat <<EOF
[Unit]
Description=OpenCode server on 127.0.0.1:4096
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$target_user
Group=$user_group
EnvironmentFile=$env_file
Environment=HOME=$user_home
Environment=PATH=$bun_bin:/usr/local/bin:/usr/bin:/bin
WorkingDirectory=$user_home
ExecStart=$bun_bin/opencode serve --hostname 127.0.0.1 --port 4096
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
)
    local unit_changed=false
    if [[ -f "$unit_path" && "$(cat "$unit_path")" == "$unit_desired" ]]; then
        log "$unit_name unit already up to date"
    else
        printf '%s\n' "$unit_desired" > "$unit_path" || error_exit "Failed to write $unit_path"
        chmod 644 "$unit_path" || error_exit "Failed to chmod $unit_path"
        systemctl daemon-reload || error_exit "Failed to reload systemd units"
        log "$unit_name unit written to $unit_path"
        unit_changed=true
    fi

    if ! systemctl is-enabled --quiet "$unit_name" 2>/dev/null; then
        systemctl enable "$unit_name" || error_exit "Failed to enable $unit_name"
        log "Enabled $unit_name"
    fi
    if [[ "$unit_changed" == true || "$env_changed" == true ]] || ! systemctl is-active --quiet "$unit_name"; then
        systemctl restart "$unit_name" || error_exit "Failed to start $unit_name"
        log "Started $unit_name"
    fi

    log "OpenCode server: http://127.0.0.1:4096"
    log "OpenCode Desktop: Settings -> Servers -> Add server (URL http://127.0.0.1:4096)"
    log "OpenCode server password: sudo cat /etc/opencode/server.env"
    log "OpenCode setup completed for $target_user"
}

main "$@"
