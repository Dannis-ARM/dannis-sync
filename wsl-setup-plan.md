# Rocky 9 WSL Setup 完善计划

> 状态：待批准 · 临时文档（后续迁到 `wsl-setup/docs/`）

## 目标

把 `wsl-setup/rhel/` 做成**幂等**的 Rocky-9 WSL provisioning：

- 新机器：检测前置 → 应用 `.wslconfig` → 下载镜像 → 导入 → 初始化
- 已有 Rocky-9：重跑即可补齐/修复
- 接入 `dannis-sync` bootstrap（component，可禁用），保留手动入口

## 前提与约束

- 只支持 Rocky Linux 9，导入/初始化前校验 `/etc/os-release`（`ID=rocky`，`VERSION_ID=9`）与 WSL 版本（Version 2）
- 只支持 WSL 2；导入时显式 `--version 2`
- 默认用户 `admin_dannis`，wheel 组，NOPASSWD sudo
- **仅支持 mirrored 网络**（Windows 11 22H2+）：不满足时直接报错并提示人工处理，不降级、不做 NAT fallback
- **禁止使用 `/mnt/*`**：所有 Windows → WSL 文件传输通过 stdin 管道（tar 流）完成，兼容禁用 automount 或自定义挂载的实例
- 不自动改 Windows 防火墙，只检测并打印命令
- 不改动现有默认发行版；需要全局 `wsl --shutdown` 前须获得批准

## 已定方案

### 系统与用户

| 项 | 方案 |
|---|---|
| 镜像 | `Rocky-9-WSL-Base.latest.x86_64.wsl`；`curl --fail` 下载到临时文件，有 `.CHECKSUM` 则校验，原子改名；导入成功后删除 `.wsl` |
| 发行版检查 | 先查是否已存在再下载；区分"wsl 查询失败"与"确实不存在"；清洗 BOM/NUL/空白后再比较 |
| 用户 | `admin_dannis`：不存在则 `useradd -m -G wheel`，已存在则 `usermod -aG wheel`；写入 `/etc/sudoers.d/wheel-nopasswd`（0440）。subuid/subgid 由 `useradd` 自动生成，不单独处理 |
| wsl.conf | **整文件覆盖**（仓库脚本为唯一来源）：`[boot] systemd=true`、`[interop] enabled=true appendWindowsPath=false`、`[user] default=<用户>`；内容相同则不写、不重启 |
| 默认发行版 | 不自动改（保持现有默认） |

### 资源与网络（`.wslconfig`，幂等合并、仅在变化时备份写入）

```ini
[wsl2]
memory=<物理内存 × 50%>   # 32G 机 16GB，16G 机 8GB
swap=<memory × 25%>        # 32G 机 4GB，16G 机 2GB
networkingMode=mirrored
autoProxy=true

[experimental]
autoMemoryReclaim=gradual
sparseVhd=true
```

- 脚本按物理内存动态计算（向下取整到 GB，最小 memory 2GB / swap 512MB），不写死示例值
- `memory`/`swap` 都是上限，按需分配、不预占；`swapFile` 用默认路径
- `.wslconfig` 是全局配置，影响本机所有 WSL 发行版
- 必须在**导入创建 VHD 之前**应用（`sparseVhd` 只对新建 VHD 生效）
- 修改后需 `wsl --shutdown` 生效（需批准）

### 代理

- 仅支持 mirrored：固定 `127.0.0.1:7890`（不用 `localhost`，避免解析到 mirrored 不支持的 `::1`）
- 移除 `get_win_ip`/`nslookup`/NAT 逻辑，无 fallback
- `clashon` 流程：确认 `curl` 可用 → 用显式代理 + 总超时测试实际依赖源（Rocky 镜像、npm registry 等）→ 成功后才 export 变量；失败输出错误并 `return 1`，init 直接中止，由人工检查 Clash 监听 7890
- `clashoff` 清除变量；新 shell 不继承（不写入 `.bashrc` 的自动启用逻辑）
- 不开 Clash `allow-lan`
- 修复 `clashon/clashoff`，写入 `admin_dannis/.bashrc` 和 `/etc/skel/.bashrc`

### 工具与配置

| 项 | 方案 |
|---|---|
| 系统包 | `git curl jq tar zip unzip tmux vim-enhanced htop openssh-clients cronie podman podman-docker fuse-overlayfs dnf-plugins-core epel-release` |
| 不装 | gcc/make/Development Tools（278 包，下载 289MB，安装约 1.2–1.5GB） |
| 包脚本 | 检查 `/run/systemd/system` 用 `-d`；移除例行 `dnf autoremove`；`crond` 必须 `is-enabled` 且 `is-active`，失败即报错；在干净镜像验证 CRB/EPEL 与 `curl-minimal` 兼容 |
| opencode | WSL 装 bun + `@opencode/cli@2.6.6`（包名已确认；版本读 `src/versions.json` 的 `opencode-cli` 键），以 `admin_dannis` 安装，显式处理本次执行及新 shell 的 PATH |
| opencode 配置 | 传入 `src/agents/opencode/configs/opencode.jsonc`；skills 由 WSL 内安装 skills CLI 后检查本地记录，缺失或不完整时联网拉取（`skills add mattpocock/skills -a opencode -g -y`，走代理）；不拷 `auth.json`/`service.json` |
| dotfiles | 通过 stdin 暂存脚本后在目标用户 Linux home 执行 `configs/unix-configs/{.bashrc,.vimrc,.tmux}-init.sh`；Git 配置部署 `configs/git-configs/.gitconfig` 到 `~/.config/git-configs/.gitconfig` 并用 `git config --global --replace-all include.path` 引入；**仓库为准，直接覆盖，不备份**（内容相同自然幂等）；difftool 仅在 `code` 可用时设置 |
| podman | 安装并启用 systemd oneshot unit 执行 `mount --make-rshared /`（`wsl.conf` 无对应配置项）；验证 `findmnt` 传播属性，并以 `admin_dannis` 实际运行带 bind mount 的 rootless 测试容器 |

### 文件传输（无 `/mnt`）

- `rockylinux-init.py` 不读取 `/mnt/<盘符>`，也不依赖路径映射
- 需要传入 WSL 的资产只有：`init-scripts/*.sh`、3 个 dotfiles 脚本、共享 `.gitconfig`、`src/agents/opencode/configs/opencode.jsonc`（约 13 个文件）；在 Windows 侧打包为 tar 字节流，经 `wsl -d <distro> -u root bash -c 'tar -xf - -C <dest>'` 的 stdin 写入 `/tmp/wsl-setup-stage/`
- bun、`@opencode/cli`、skills CLI 及 Matt Pocock skills 均由 WSL 内联网下载（走代理），不通过 tar 传入，也不 git clone 仓库
- 支持含空格路径；结束时清理暂存目录

## 执行流程（幂等）

1. **前置检测**：Windows 11 22H2+ / WSL 版本 / Clash 7890 监听；不满足直接中止并提示人工处理
2. 应用 `.wslconfig`（有变化需批准后 `wsl --shutdown`）
3. 导入（如不存在）：检查发行版存在性 → 下载校验 → `wsl --import --version 2` → 校验 os-release → 删除 `.wsl`
4. init（经 stdin 暂存后执行）：
   - 创建/补齐用户（wheel + sudoers）
   - 覆盖 `wsl.conf`（有变化则 `wsl -t` 目标发行版，并在每次调用后检查退出码）
   - 配置 proxy → 装包 → dotfiles → opencode → podman shared mount unit
   - 校验默认用户与 PID 1 systemd

## Bug 修复

1. `clashon` 只写进 root/skel → 写入默认用户 `.bashrc`
2. `systemd=true` 首次不生效 → 写完 `wsl.conf` 后 terminate 再继续
3. PowerShell `Test-DistroExists` / Python `distro_exists` 受编码与 NUL 影响 → 清洗后比较，并区分查询失败
4. 导入后 `.wsl` 文件未删 → 成功后删除
5. `#Requires -RunAsAdministrator` 多余 → 移除
6. `install-rocklinux.ps1` 先下载再判断存在 → 存在性检查提前；`curl` 加 `--fail` 并写临时文件
7. `clashon` 依赖 `nslookup` → 改为 mirrored 直连 `127.0.0.1:7890`，失败即中止
8. `create-user.sh` 已存在用户不修 → 已存在也确保 wheel + sudoers
9. `configure-wslconf.sh` 每次无条件重写 → 内容相同则不写、不重启；增加 `[user] default=`
10. Python 忽略 terminate / set-default-user 退出码 → 检查并报错
11. `install-with-proxy.sh` 用 `-f` 判断 systemd 目录、吞掉 crond 失败、每次 `autoremove` → 修正并强制校验
12. `copy_to_wsl` 依赖 `/mnt` 与未引用路径 → 改为 tar over stdin

## 改动文件

- `wsl-setup/rhel/install-rocklinux.ps1`：上述 3/4/5/6、`--version 2`、os-release 校验
- `wsl-setup/rhel/rockylinux-init.py`：重排流程与幂等编排、stdin 暂存、修 `distro_exists`、检查所有退出码
- `wsl-setup/rhel/init-scripts/configure-wslconf.sh`：整文件覆盖（内容相同跳过）+ `[user] default=` + podman shared mount systemd unit
- `wsl-setup/rhel/init-scripts/create-user.sh`：简化为 useradd/usermod/wheel/sudoers
- `wsl-setup/rhel/init-scripts/setup-clash.sh`：默认用户、仅 mirrored `127.0.0.1:7890`
- `wsl-setup/rhel/init-scripts/install-with-proxy.sh`：精简包列表（含 `cronie`、`fuse-overlayfs`）、修正校验
- 新增 `wsl-setup/rhel/init-scripts/setup-dotfiles.sh`（仓库为准，直接覆盖）
- 新增 `wsl-setup/rhel/init-scripts/install-opencode.sh`
- 新增 `.wslconfig` 管理脚本（PowerShell，幂等合并）
- 新增 `wsl-setup/rhel/setup-wsl.ps1`：供 bootstrap 与手动入口串联前置检测 → `.wslconfig` → 导入 → Python init（`runner.py` 只支持 `.ps1/.bat/.cmd`）
- `src/bootstrap/registry.py`：注册 WSL component 到 `INSTALL_ORDER`，`pre_check` 不用"发行版存在"（避免跳过修复）
- `wsl-setup/docs/ARCHITECTURE.md`：更新结构、流程与 stdin 传输说明（与计划同步）

## 执行与验证（批准后）

1. **先只改代码，不运行**
2. 批准后应用 `.wslconfig` 并 `wsl --shutdown` 重启
3. 批准后对现有 Rocky-9 重跑幂等 init

验收：
- [ ] `wsl -l -v` 为 Version 2，默认发行版未被改动
- [ ] `clashon/clashoff` 可用且代理连通；Clash 未监听时 clashon 报错且 init 中止
- [ ] `systemctl is-system-running` 正常（degraded 时列出失败单元），`crond` `is-enabled` 且 `is-active`
- [ ] `podman info` 无 shared mount 警告，`findmnt` 显示 shared，`admin_dannis` 可运行带 bind mount 的 rootless 容器
- [ ] `opencode --version` = 2.6.6（读自 `src/versions.json`），skills 与配置生效
- [ ] dotfiles 生效且与仓库一致
- [ ] 重启后 `free -h` 内存上限符合规则（32G 机 16G / 4G；允许内核开销与显示舍入）
- [ ] `.wsl` 下载文件已清理
- [ ] 场景验证：干净导入 / 已有实例修复 / 无变化二次执行（无重复配置、无额外重启）/ 代理失败后重试

## 待确认

- 批准实现代码后，再单独批准应用 `.wslconfig`、`wsl --shutdown` 及对现有 Rocky-9 执行
- `wsl-setup-plan.md` 目前已被 Git 跟踪：是否 `git rm --cached` 并 ignore，待定
