# 实现要点与踩坑记录

GTK3 + GVfs 实现的 SMB 共享透明悬浮窗。以下是让它在 UOS/DDE 上稳定工作的
关键决策，改脚本前务必了解，否则容易回退到坏状态。

## 运行环境依赖

- `python3-gi` + gir1.2-gtk-3.0 + gir1.2-gdkpixbuf（系统 `/usr/bin/python3`，
  注意沙箱里的 `python3` 可能没有 `gi`，必须用 `/usr/bin/python3`）
- `python3-pil`（Pillow）：生成暗化背景 pixbuf
- `gir1.2-gio-2.0` 的 SMB 后端（gvfs-backends）：`gio mount smb://...`
- X11 + 合成器（透明依赖）；纯 Wayland 下 `Gdk.pixbuf_get_from_window` 行为不同

## 窗口几何锁定

窗口要固定尺寸/位置、不可拖动缩放、只留垂直滚动条：

- `apply_initial_geometry()` 里用 `Gdk.Geometry` + `set_geometry_hints(win, geom,
  MIN_SIZE|MAX_SIZE)`（min=max=W/H）。`set_size_request`/`self.resize` 都压不住——
  IconView 自然宽度极大、ScrolledWindow 有最小宽，GTK 会把窗撑到 ~266px，
  只有 geometry_hints 能锁死。
- 标题/状态标签加 `set_ellipsize`，状态标签 `set_max_width_chars(1)` 压低最小宽请求。
- `set_resizable(False)`；滚动 `set_policy(NEVER, AUTOMATIC)`。
- 两列小图标：`iconview.set_columns(2)` + `set_item_width(68)` + cell `wrap-width=50`
  + 外层 margin 左右 6。只用 set_item_width 无法强制两列。

## "透出壁纸"的半透明背景

X11/GTK3 **真正的窗口级透明不可行**：RGBA visual 在裸窗口有效，但一旦加入
ScrolledWindow/IconView，viewport 自带 GdkWindow 会画白色背景覆盖透明；CSS
`background-color:transparent`、`set_background(None)`、给子部件 connect draw
（返回 True 会阻止子部件绘制导致图标消失）都失败。

采用**壁纸采样 + 暗化填充**模拟：`capture_background()` 用
`Gdk.pixbuf_get_from_window(root, sx, sy, 1, 1)` 读窗口四角/四边外侧 8 个像素，
取各通道中位数 × 0.77（实测参考图比例）填充整窗。每 2 秒刷新跟随定时壁纸。
加连续两次一致确认，防活动窗口遮挡采样点导致背景乱跳。`on_draw` 必须
`return False`（返回 True 会阻止 IconView 绘制）。

## 拖拽（最容易踩坑）

同时是 drag source（拖出）和 drag dest（拖入），用 `text/uri-list`。

拖出时**按目标窗口类型分别给 URI**（`on_drag_data_get`）：
- 目的地是 **DDE 桌面**（`get_dest_window().get_xid()` → `xprop WM_CLASS` 含
  `dde-desktop`）→ 给 **file://** URI
- 目的地是 **dde-file-manager** → 给原始 **smb://** URI

原因：DDE 桌面**不接收 smb://**，只接受 file://；而 dde-file-manager 反之。

**GVfs 路径转 file:// 的坑**：`Gio.File.new_for_path(gvfs_path).get_uri()` 会把
`/run/user/UID/gvfs/smb-share:server=..,share=..` 又**自动转回 smb://**。必须手动
`'file://' + urllib.parse.quote(local_path, safe='/:,=')`。`GFile.get_path()` 在已
挂载时返回本地挂载路径。

模拟拖拽验证（xdotool）：mousedown 后分多步 mousemove（过 GTK 阈值），每步
sleep ~0.25，到目标停 ~1s 再 mouseup。落点被别的窗口盖住会造成"失败"假象——
用 `xdotool getmouselocation` 查落点 WINDOW 的 WM_CLASS 确认真实目标；同名文件
已存在时拖入不增加文件数。

## 挂载掉线恢复

隔夜/重启后 GVfs SMB 挂载会掉（`gio list` 报"指定的位置未挂载"），但网络层
（`/dev/tcp/IP/445`）通常仍通，`gio mount smb://...` 凭已缓存凭据静默重挂。
启动器 Exec 用 `sh -c "gio mount '<uri>' >/dev/null 2>&1; exec python3 ... "`
串联，保证每次打开自动重挂。

## 右键菜单

5 项：打开 / 重命名 / 删除 / 查看·复制路径 / 属性。
- 剪贴板：`Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(t,-1)` 后 `store()`。
- 属性：`query_info('standard::name,standard::type,standard::size,
  standard::content-type,time::modified')`；文件夹大小显示"—"；时间用
  `GLib.DateTime.new_from_unix_utc(ts).to_local().format(...)`。
- 删除目前是永久删除（`gfile.delete`），如需更安全可改 `gfile.trash()`。

## 进程常驻

`nohup ... &` 在部分 shell 下进程会被回收（窗口残留但内容不更新）。用工具的
后台常驻方式启动，或 systemd user service / 桌面自启动项。
