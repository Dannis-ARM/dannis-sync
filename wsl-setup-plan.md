# Rocky 9 WSL Setup 完善计划

> 状态：待批准 · 临时文档（后续迁到 `wsl-setup/docs/`）

## 目标

把 `wsl-setup/rhel/` 做成**幂等**的 Rocky-9 WSL provisioning：

- 新机器：下载镜像 → 导入 → 初始化
- 已有 Rocky-9：重跑即可补齐/修复
- 接入 `dannis-sync` bootstrap（component，可禁用），保留手动入口

## 前提

- 只支持 Rocky Linux 9
- 默认用户 `admin_dannis`，wheel 组，NOPASSWD sudo
- 代理面向 Windows 11 22H2+（`mirrored` 可用）；Win10 仅提示
- 不自动改 Windows 防火墙，只检测并打印命令

## 已定方案

### 系统与用户

| 项 | 方案 |
|---|---|
| 镜像 | `Rocky-9-WSL-Base.latest.x86_64.wsl`，导入后删除；有 checksum 则校验 |
| 用户 | `admin_dannis` + wheel + NOPASSWD |
| 默认发行版 | 不自动改（保持现有默认） |

### 资源与网络（`.wslconfig`，幂等合并、改前备份）

```ini
[wsl2]
memory=16GB            # 物理内存 × 50%：32G 机 16GB，16G 机 8GB
swap=4GB               # memory 上限 × 25%：16GB 机 2GB
networkingMode=mirrored
autoProxy=true

[experimental]
autoMemoryReclaim=gradual
sparseVhd=true
```

- `memory`/`swap` 都是上限，按需分配、不预占
- `swapFile` 用默认路径不单独指定
- 修改后需 `wsl --shutdown` 生效

### 代理

- 主方案：`localhost:7890`（mirrored）
- fallback：`nslookup` 取 Windows IP
- 不开 Clash `allow-lan`
- 修复 `clashon/clashoff`，写入 `admin_dannis/.bashrc` 和 `/etc/skel/.bashrc`

### 工具与配置

| 项 | 方案 |
|---|---|
| 系统包 | `git curl jq tar zip unzip tmux vim-enhanced htop openssh-clients podman podman-docker dnf-plugins-core epel-release` |
| 不装 | gcc/make/Development Tools（278 包，下载 289MB，安装约 1.2–1.5GB） |
| opencode | WSL 装 bun + `@opencode/cli@2.6.6`（与 `versions.json` 对齐） |
| opencode 配置 | 同步 `opencode.jsonc` + Matt Pocock skills；不拷 `auth.json`/`service.json` |
| dotfiles | 执行仓库 `configs/unix-configs/{.bashrc,.vimrc,.tmux}-init.sh` 和 `configs/git-configs/.gitconfig-init.sh` |
| podman | init 加 `mount --make-rshared /`，消除 rootless 警告 |

## Bug 修复

1. `clashon` 只写进 root/skel → 改为写入默认用户 `.bashrc`
2. `systemd=true` 首次不生效 → 写完 `wsl.conf` 后 terminate 再继续
3. `Test-DistroExists` 受 UTF-16 NUL 影响 → 清洗后再比较
4. 导入后 `.wsl` 文件未删 → 成功后删除
5. `#Requires -RunAsAdministrator` 多余 → 移除

## 改动文件

- `wsl-setup/rhel/install-rocklinux.ps1`：上述 3/4/5
- `wsl-setup/rhel/rockylinux-init.py`：重排流程（wsl.conf → terminate → 用户 → proxy → 装包 → dotfiles → opencode → podman），幂等
- `wsl-setup/rhel/init-scirpts/configure-wslconf.sh`：保留现有项，加 podman shared mount 配置
- `wsl-setup/rhel/init-scirpts/setup-clash.sh`：写入默认用户、mirrored 优先
- `wsl-setup/rhel/init-scirpts/install-with-proxy.sh`：精简包列表
- 新增 `wsl-setup/rhel/init-scirpts/setup-dotfiles.sh`
- 新增 `wsl-setup/rhel/init-scirpts/install-opencode.sh`
- 新增 `.wslconfig` 管理脚本（PowerShell，幂等合并）
- `src/bootstrap/registry.py`：注册 WSL component
- `wsl-setup/docs/ARCHITECTURE.md`：更新结构与流程

## 执行与验证（批准后）

1. **先只改代码，不运行**
2. 批准后对现有 Rocky-9 重跑幂等 init
3. 批准后合并 `.wslconfig` 并 `wsl --shutdown` 重启

验收：
- [ ] `wsl -l -v` 为 Version 2
- [ ] `clashon/clashoff` 可用且代理连通
- [ ] `systemctl is-system-running` 正常，`crond` 运行
- [ ] `podman info` 无 shared mount 警告
- [ ] `opencode --version` = 2.6.6
- [ ] dotfiles 生效
- [ ] 重启后 `free -h` 内存上限符合规则（32G 机 16G / 4G）
- [ ] `.wsl` 下载文件已清理

## 待确认

- 批准实现代码后，再单独批准对现有 Rocky-9 执行
- `wsl-setup-plan.md` 默认不提交 Git
