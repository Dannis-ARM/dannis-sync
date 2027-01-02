# iOS setup (WSL + Podman + xtool)

本目录记录在 **Windows + WSL** 上使用 `xtool` 的当前配置，便于复现和排查。

## 环境

- 宿主机：Windows 11 + WSL2
- WSL 发行版：**Rocky Linux 9.8**（x86_64，glibc 2.34），用户 `admin_dannis`
- 容器引擎：**Podman 5.8.2（rootless）**；不使用 Docker，不使用 Docker Compose
- 文件位置：全部放在 WSL 原生文件系统 `~` 下（不使用 `/mnt/*` 挂载盘）
- Swift：`6.4.4`（swiftly，UBI9 构建，装在 `~/.local/share/swiftly`；版本固定在 `src/versions.json`）
- xtool：官方 release `1.27.0` 的 `xtool-x86_64.AppImage`（55 MB）

## 为什么需要 Podman 包一层

官方 AppImage 在 Ubuntu 22.04 上构建，要求 `GLIBC_2.35` / `GLIBCXX_3.4.30`；
Rocky 9 自带 glibc 2.34，原生直接运行会报：

```
/lib64/libm.so.6: version `GLIBC_2.35' not found
/lib64/libstdc++.so.6: version `GLIBCXX_3.4.30' not found
```

因此使用 **Ubuntu 22.04 基础镜像**（glibc 2.35，和官方构建环境一致）通过 Podman 运行 AppImage。
镜像里只额外安装了 `ca-certificates`，其余全部使用 AppImage 自带内容。
基础镜像直接从 Docker Hub 拉取，走 `clashon` 代理（不配置国内 mirror）。

> 注：xtool 官方 Dockerfile 的基础镜像是 `swift:6.4.2-jammy`（Ubuntu 22.04），不是这个运行时镜像；
> 这里只是借用它的 glibc，不涉及编译源码。

## 文件清单

| 文件 | 作用 |
|---|---|
| `install_swift.py` | 安装 Swift 6.4（swiftly，UBI9 构建）及系统依赖 |
| `install_xtool.py` | 下载 xtool AppImage、构建 Podman 镜像、安装启动脚本 |
| `verify.py` | 校验 Swift 与 xtool 版本 |
| `Containerfile` | 构建 `localhost/xtool:<version>`：`ubuntu:22.04` + Swift 运行所需库 |
| `xtool` | 启动脚本（安装到 `~/.local/bin/xtool`），用 Podman 运行 AppImage |
| `usb/install-usbmuxd.sh` | 可选：在 WSL 安装 `usbmuxd` + `libimobiledevice-utils`（仅真机直连需要） |
| `windows/install-usbipd.ps1` | 可选：Windows 安装 `usbipd-win`（仅真机直连需要，管理员） |
| `windows/attach-ipad.ps1` | 可选：把 USB 连接的 iPad 绑定并挂载进 WSL（仅真机直连需要，管理员） |

`src/wsl/ios-setup/` 下的脚本和 `Containerfile`、`xtool` 是源文件，由 WSL provisioning
在初始化 Rocky 9 时通过 tar over stdin 送入 WSL 安装，不需要手动复制。

## 安装（推荐）

xtool 的基础安装已并入 WSL provisioning：运行 bootstrap 的 `WSL Rocky 9` 组件
（或手动 `src/wsl/setup_wsl.py`）即可，版本由 `src/versions.json` 的 `xtool` 固定。
所有下载（GitHub release AppImage、`docker.io/library/ubuntu:22.04`）和镜像构建都通过
`clashon`（`127.0.0.1:7890`）走代理，**不使用国内镜像源**。

需要真机直连（`xtool devices` / `xtool install` / `xtool dev run`）时再执行：

```bash
bash src/wsl/ios-setup/usb/install-usbmuxd.sh
```

Windows 侧（管理员 PowerShell）：

```powershell
.\src\wsl\ios-setup\windows\install-usbipd.ps1
# 连接 iPad、解锁并点“信任此电脑”后：
.\src\wsl\ios-setup\windows\attach-ipad.ps1 -WslDistro Rocky-9
```

> **只构建 IPA 不需要 USB/usbmuxd/usbipd**：`xtool dev build --ipa`（默认不签名）生成的 IPA
> 可直接交给 Windows 上的 iLoader 签名并安装。只有想从 WSL 直接操作设备时才需要下面的 USB 步骤。

### 手动步骤（等价，供排查）

在 WSL 内先 `clashon`（在 `/mnt` 下操作只是排查用，正常由 provisioning 完成）：

### 1. 下载官方 AppImage

```bash
clashon
mkdir -p ~/.local/share/xtool
curl -fL https://github.com/xtool-org/xtool/releases/download/1.27.0/xtool-x86_64.AppImage \
  -o ~/.local/share/xtool/xtool.AppImage
chmod +x ~/.local/share/xtool/xtool.AppImage
echo 1.27.0 > ~/.local/share/xtool/xtool.version
```

`releases/latest` 当前指向 `1.27.0`（stable）；`2.0.0-beta.*` 为预发布版本，按需自行改版本号。

### 2. 构建最小容器镜像

```bash
podman build -t localhost/xtool:1.27.0 -f Containerfile .
```

Podman 继承 `clashon` 导出的 `HTTP_PROXY`/`HTTPS_PROXY`，直接走 Docker Hub，无需配置 mirror。
如果之前装过旧版 `ios-setup` 的 `~/.config/containers/registries.conf`，provisioning 会自动清理
（或手动 `rm ~/.config/containers/registries.conf`）。

### 3. 安装启动脚本

```bash
cp xtool ~/.local/bin/xtool
chmod +x ~/.local/bin/xtool
```

`~/.local/bin` 已在 `PATH` 中。

### 4. 验证

```bash
xtool --version   # xtool 1.27.0
xtool --help
```

## 启动脚本说明

`~/.local/bin/xtool` 等价于：

```bash
podman run --rm -i --userns=keep-id \
  -v "$HOME:$HOME" -w "$PWD" -e HOME="$HOME" --security-opt label=disable \
  localhost/xtool:1.27.0 "$HOME/.local/share/xtool/xtool.AppImage" "$@"
```

- 镜像内设置 `APPIMAGE_EXTRACT_AND_RUN=1`（容器内无 FUSE）。
- 如果当前目录不在 `$HOME` 下，会额外挂载 `$PWD`（例如 `~/projects` 下的项目正常；放在 `/mnt/e` 等 Windows 盘性能会很差，不建议）。
- 若宿主机存在 `/var/run/usbmuxd` 套接字，会自动挂载进容器供真机通信使用。
- 配置/登录态保存在宿主 `$HOME`（xtool 的配置目录），容器删除后仍保留。
- Swift 由 `install_swift.py` 通过 swiftly 装在宿主 `~/.local/share/swiftly`；xtool 在容器内调用 Swift 时需要把该目录加入 `PATH`。

## 体积与性能（实测）

| 项目 | 数值 |
|---|---|
| `xtool.AppImage` | 55 MB |
| `localhost/xtool:1.27.0` 镜像 | 84~87 MB（与 `ubuntu:22.04` 共享层） |
| `ubuntu:22.04` 基础镜像 | 80.8 MB |
| Podman 存储总占用（含原有 alpine 8.76 MB） | 97 MB |
| 每次运行 `/tmp` 临时解压 AppImage | 164 MB（退出自动清理） |
| `xtool --version` 固定开销 | 约 0.47~0.55 s（`podman run` 启动约 0.14 s，AppImage 解压约 0.3 s） |
| `swift build` 等实际工作 | 无虚拟化损耗，接近原生 |

可选优化（尚未做）：把 AppImage 预解压到 `~/.local/share/xtool/app/` 并直接运行 `AppRun`，
可去掉每次约 0.3 s 的解压开销，代价是常驻 164 MB 磁盘（可删掉 AppImage）。

## 目录布局与 `$HOME`

容器默认只挂载 `$HOME`（以及当前目录 `$PWD`，如果它不在 `$HOME` 下），所以文件只要在 `$HOME` 下就可见。
但**不往 `~` 根目录堆大文件**，按 XDG 约定分开放：

| 路径 | 内容 |
|---|---|
| `~/.local/bin/xtool` | 启动脚本（仅几 KB） |
| `~/.local/share/xtool/xtool.AppImage` | 官方 AppImage（约 55 MB） |
| `~/.local/share/xtool/xtool.version` | 已安装版本标记（provisioning 据此决定是否重下） |
| `~/.local/share/containers/` | Podman 镜像存储 |
| `~/.config/xtool/`、`~/.cache/xtool/` | xtool 登录态 / 缓存（由 xtool 自己创建） |

`Xcode.xip` 这类大安装包建议放在 `~/projects/xtool/` 等目录（不要放 `~` 根目录），在对应目录执行
`xtool sdk install ./Xcode.xip` 即可；容器挂载了 `$HOME`，该路径可见。

## 尚未完成的步骤

1. `xtool setup`：选择 Apple 登录方式（API Key / Apple ID 密码）并配置 SDK（需要 `Xcode.xip`，当前文档要求 Xcode 27.1）。
   - `Xcode.xip` 必须放在容器可见的路径（`$HOME` 或当前目录下）。
   - 仅生成未签名 IPA（交给 iLoader 签名安装）时不需要 Apple 登录/USB；`xtool dev build --ipa` 即可。
2. 真机连接（可选）：运行 `usb/install-usbmuxd.sh` 和 Windows 侧 `install-usbipd.ps1` / `attach-ipad.ps1`。
3. 升级 xtool：改 `src/versions.json` 的 `xtool` 版本号后重新运行 WSL provisioning，
   会自动下载新 AppImage 并重建镜像；旧 `localhost/xtool:<旧版本>` 镜像可按需
   `podman rmi` 清理。

## 参考

- <https://github.com/xtool-org/xtool>
- <https://xtool.sh/documentation/xtool/installation-linux>
- <https://github.com/xtool-org/xtool/blob/main/Dockerfile>
- <https://github.com/xtool-org/xtool/blob/main/Linux/README.md>
