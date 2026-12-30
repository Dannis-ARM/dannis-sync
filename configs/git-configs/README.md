# Git Configuration

## Deployment

[.gitconfig](.gitconfig) is the single source of truth for shared Git settings
(including the Clash proxy at `127.0.0.1:7890`). It is deployed to
`~/.config/git-configs/.gitconfig`, and `~/.gitconfig` references it with a
single `include.path` entry. Machine-local overrides go after the include line
in `~/.gitconfig`.

- Windows: the `Git Config` bootstrap component runs
  `src/tools/git/setup-git-config.ps1`.
- WSL: `wsl-setup/rhel/init-scripts/setup-dotfiles.sh` stages the same file and
  sets the include on the target user.

Both are idempotent and use `git config --global --replace-all include.path`,
so rerunning never duplicates the include entry.

## Credential Helpers

### Windows
Use Windows Credential Manager:
```powershell
git config --global credential.helper manager
```

### Linux
Store credentials in plain text at `~/.git-credentials`:
```bash
git config --global credential.helper store
```

## SSH over HTTPS (Port 443)

Fix "Connection timed out" for GitHub on port 22 by using port 443 instead.

### Quick Setup
```bash
mkdir -p ~/.ssh
cat <<'EOF' > ~/.ssh/config
Host github.com
  Hostname ssh.github.com
  Port 443
EOF
```

### Manual Setup
Edit `~/.ssh/config` and add:
```
Host github.com
  Hostname ssh.github.com
  Port 443
```

### Verify
```bash
ssh -Tv git@github.com
```

## Reference
- [Stack Overflow: Fix SSH connection timeout](https://stackoverflow.com/questions/15589682/how-to-fix-ssh-connect-to-host-github-com-port-22-connection-timed-out-for-g)

