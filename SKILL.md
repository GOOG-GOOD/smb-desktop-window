---
name: smb-desktop-window
description: 在 Linux（UOS/DDE/GNOME/XFCE 等 X11 桌面）上创建半透明悬浮小窗，实时展示 SMB/SFTP 网络共享目录，支持双击打开、拖入复制、拖出到桌面/文件管理器、删除/重命名、右键查看路径与属性。当用户想要"把网络共享做成桌面悬浮窗""SMB 共享目录常驻桌面""透明文件窗口""跨系统共享文件夹拖拽"时使用。
agent_created: true
---

# SMB 共享桌面悬浮窗

用 GTK3 + GVfs 实现一个固定位置、半透明（透出壁纸）的桌面悬浮窗，展示某个
SMB/SFTP 共享目录的内容，并支持完整文件操作与跨应用拖拽。核心脚本已就绪，
按下面步骤为具体共享地址完成配置与安装即可。

## 何时使用

用户希望把某个网络共享（`smb://host/share/path`、`sftp://...`）以常驻桌面的
小窗口呈现，像本地文件夹一样可打开、拖入、拖出、改名、删除。典型触发语：
"共享目录做成桌面悬浮窗""透明显示 SMB 文件夹""Windows 共享在 Linux 桌面拖拽"。

## 前置条件

- X11 桌面 + 合成器（透明、拖拽依赖）。
- 系统 Python3 带 `gi` + GTK3 + GdkPixbuf + Gio，以及 Pillow（`python3-gi`
  `gir1.2-gtk-3.0` `gir1.2-gdkpixbuf-2.0` `python3-pil` `gvfs-backends`）。
- 目标共享可访问（首次 `gio mount` 可能需要输入账号密码，之后凭据缓存）。
- **务必用 `/usr/bin/python3`**（沙箱/虚拟环境的 `python3` 可能没有 `gi`）。

## 使用流程

1. **确认共享地址**：拿到 `smb://host/share/path`（或 sftp）。若不确定，先
   `gio mount <uri>` 试挂，再 `gio list <uri>` 确认能列出文件。

2. **安装并挂载**（一步：挂载 + 写配置 + 可选生成桌面启动器）：
   ```bash
   /usr/bin/python3 scripts/setup_desktop.py \
     --uri='smb://host/share/path' \
     --name=work \
     --size=230x520 --pos=1679,342 \
     --launcher=~/Desktop/共享桌面窗口.desktop
   ```
   `--launcher` 可省略（省略则只挂载 + 写配置）。生成的启动器 `Exec` 先
   `gio mount` 再开窗口，解决隔夜/重启后挂载掉线。

3. **启动窗口**：双击桌面启动器，或直接运行：
   ```bash
   /usr/bin/python3 scripts/smb_transparent_window.py --name=work
   ```
   常驻运行用后台任务方式（`nohup &` 在部分环境会被回收）。

4. **调整**：位置/大小改配置或 `--size=宽x高 --pos=x,y`。多个共享用不同
   `--name=` 各自独立配置（`~/.config/smb_desktop_window.<name>.json`）。

## 功能一览

- 双击打开文件/目录（`Gio.AppInfo.launch_default_for_uri`）
- 拖入窗口 → 复制到共享；拖出到桌面或文件管理器 → 复制出来
- 右键菜单：打开 / 重命名 / 删除 / 查看·复制路径 / 属性
- Delete 删除、F2 重命名；标题栏悬停淡入；每 10 秒自动刷新（无变化不重建，
  保留选中与滚动位置）

## 关键实现须知

修改脚本或排查问题前，先读 `references/implementation-notes.md`。里面有让本窗
在 DDE 上稳定工作的必要决策，尤其：

- **拖拽 URI 按目标分发**：DDE 桌面只收 `file://`、dde-file-manager 只收
  `smb://`；GVfs 路径必须手动构造 `file://`（`Gio` 会把挂载点转回 smb://）。
- **真窗口透明不可行**，用壁纸采样 ×0.77 暗化填充模拟，`on_draw` 必须
  `return False`。
- **几何锁定**只能靠 `set_geometry_hints`（min=max），否则被 IconView 撑大。
- 挂载掉线用 `gio mount` 静默重挂。

## 适配其他桌面

若目标不是 DDE：`on_drag_data_get` 里对桌面的 WM_CLASS 判断（`dde-desktop`）需按
实际桌面文件管理器调整（GNOME Nautilus 桌面、PCManFM 等）；其余逻辑通用。
