# smb-desktop-window

在 Linux（UOS / DDE / GNOME / XFCE 等 X11 桌面）上，把一个 **SMB / SFTP 网络共享目录**
做成常驻桌面的**半透明悬浮小窗**，像本地文件夹一样使用。

![类型](https://img.shields.io/badge/platform-Linux%20X11-orange)
![语言](https://img.shields.io/badge/lang-Python%203%20%2B%20GTK3-blue)
![许可](https://img.shields.io/badge/license-MIT-green)

## 功能

- 🪟 固定位置、半透明（透出桌面壁纸）的图标视图小窗，实时展示共享目录
- 🖱️ 双击打开文件；**拖入**窗口复制到共享；**拖出**到桌面 / 文件管理器复制出来
- 🗂️ 右键菜单：打开 / 重命名 / 删除 / 查看·复制路径 / 属性
- ⌨️ Delete 删除、F2 重命名；标题栏悬停淡入；每 10 秒自动刷新（无变化不重建，保留选中与滚动）
- 💾 位置 / 大小 / 地址持久化；多共享用 `--name` 各存各的
- 🔌 启动器自带 `gio mount` 自动重挂，解决隔夜 / 重启后挂载掉线

## 依赖

- X11 桌面 + 合成器（透明与拖拽依赖）
- `python3-gi`、`gir1.2-gtk-3.0`、`gir1.2-gdkpixbuf-2.0`、`python3-pil`、`gvfs-backends`
- 用**系统** `/usr/bin/python3`（需带 `gi`）

Debian/UOS 安装：
```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 python3-pil gvfs-backends
```

## 快速开始

```bash
# 一步：挂载 + 写配置 + 生成桌面启动器
/usr/bin/python3 scripts/setup_desktop.py \
  --uri='smb://host/share/path' \
  --name=work \
  --size=230x520 --pos=1679,342 \
  --launcher=~/Desktop/共享桌面窗口.desktop

# 或直接运行窗口
/usr/bin/python3 scripts/smb_transparent_window.py --uri='smb://host/share/path' --name=work
```

首次挂载可能需要输入共享账号密码，之后 GVfs 缓存凭据。

## WorkBuddy Skill

本目录同时是一个 [WorkBuddy](https://www.workbuddy.cn) skill。把整个目录放到
`~/.workbuddy/skills/smb-desktop-window/` 即可被 WorkBuddy 自动识别调用。

- `SKILL.md` — skill 说明与使用流程
- `scripts/` — `smb_transparent_window.py`（主程序）、`setup_desktop.py`（安装器）
- `references/implementation-notes.md` — 让它在 DDE 上稳定工作的关键决策与踩坑
  （拖拽 URI 按目标分发、真窗口透明不可行、几何锁定、挂载恢复等）

## 已知限制

- 依赖 X11；纯 Wayland 下截图取壁纸的方式需调整
- 拖出对目标文件管理器有适配（默认适配 DDE，其它桌面见 SKILL.md）
- 删除为永久删除，非回收站

## 许可

MIT
