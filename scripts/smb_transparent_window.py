#!/usr/bin/env /usr/bin/python3
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('Gio', '2.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, Gdk, GLib, Gio, Pango, GdkPixbuf
import cairo
import math
import sys
import json
import os
import subprocess
import urllib.parse
from PIL import Image

# 目标共享地址解析优先级：命令行 --uri > 环境变量 SMB_WINDOW_URI > 配置文件。
# 支持多个窗口：用 --name=标签 区分各自的配置文件（默认 default）。
REFRESH_SECONDS = 10
WIN_W, WIN_H = 230, 520
WIN_X, WIN_Y = 1679, 342


def parse_args():
    result = {'w': None, 'h': None, 'x': None, 'y': None,
              'uri': None, 'name': 'default'}
    for arg in sys.argv[1:]:
        if arg.startswith('--size='):
            parts = arg.split('=', 1)[1].lower().split('x')
            if len(parts) == 2:
                try:
                    result['w'], result['h'] = int(parts[0]), int(parts[1])
                except ValueError:
                    pass
        elif arg.startswith('--pos='):
            parts = arg.split('=', 1)[1].split(',')
            if len(parts) == 2:
                try:
                    result['x'], result['y'] = int(parts[0]), int(parts[1])
                except ValueError:
                    pass
        elif arg.startswith('--uri='):
            result['uri'] = arg.split('=', 1)[1]
        elif arg.startswith('--name='):
            result['name'] = arg.split('=', 1)[1]
    return result


_ARGS = parse_args()
_PROFILE = _ARGS['name'] or 'default'
CONFIG_PATH = os.path.expanduser(
    '~/.config/smb_desktop_window.%s.json' % _PROFILE)
CONFIG_DIR = os.path.dirname(CONFIG_PATH)


def load_uri():
    uri = _ARGS['uri'] or os.environ.get('SMB_WINDOW_URI')
    if not uri and os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                uri = json.load(f).get('uri')
        except Exception:
            uri = None
    if not uri:
        sys.stderr.write(
            '缺少共享地址：用 --uri=smb://host/share/path 或环境变量 '
            'SMB_WINDOW_URI 指定，或先运行 setup_desktop.py --uri=... 生成配置。\n')
        sys.exit(2)
    return uri


URI = load_uri()
HOST_LABEL = urllib.parse.urlsplit(URI).netloc or URI


def load_geometry():
    w, h, x, y = WIN_W, WIN_H, WIN_X, WIN_Y
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            w = int(saved.get('w', w))
            h = int(saved.get('h', h))
            x = int(saved.get('x', x))
            y = int(saved.get('y', y))
        except Exception:
            pass
    args = parse_args()
    w = args['w'] if args['w'] is not None else w
    h = args['h'] if args['h'] is not None else h
    x = args['x'] if args['x'] is not None else x
    y = args['y'] if args['y'] is not None else y
    return w, h, x, y


W, H, X, Y = load_geometry()

CSS = b'''
.panel {
    background-color: transparent;
    border: none;
    border-radius: 18px;
}
.title {
    color: #ffffff;
    font-size: 15px;
    font-weight: 500;
    text-shadow: 0 1px 3px #000000;
}
.subtitle {
    color: #d7dde6;
    font-size: 11px;
    text-shadow: 0 1px 3px #000000;
}
.row {
    color: #ffffff;
    font-size: 13px;
    padding: 3px 8px;
    text-shadow: 0 1px 3px #000000;
}
.close {
    color: #ffffff;
    background-color: rgba(255,255,255,0.10);
    border-radius: 12px;
    min-width: 24px;
    min-height: 24px;
}
.list {
    background-color: transparent;
}
.iconview {
    background-color: transparent;
    color: #ffffff;
    text-shadow: 0 1px 3px #000000;
}
.iconview:selected,
iconview.view:selected {
    background-color: rgba(255, 255, 255, 0.18);
    background-image: none;
    box-shadow: none;
    color: #ffffff;
    border-radius: 8px;
    text-shadow: 0 1px 3px #000000;
}
.iconview:hover,
iconview.view:hover {
    background-color: rgba(255, 255, 255, 0.18);
    background-image: none;
    border-radius: 8px;
}
'''

class SMBWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title='共享桌面')
        self.get_style_context().add_class('smb-window')
        self.set_position(Gtk.WindowPosition.NONE)
        self.set_decorated(False)
        # 正常窗口层级：可被活动窗口遮挡，不总在最前
        self.set_keep_above(False)
        self.set_skip_taskbar_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        self.set_default_size(W, H)
        self.move(X, Y)
        self.set_app_paintable(True)
        screen = Gdk.Screen.get_default()
        visual = screen.get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)
        self.connect('draw', self.on_draw)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self._save_timer = None
        self._pending_geometry = None
        self._ready_to_save = False
        self.connect('configure-event', self.on_configure)
        self.connect('enter-notify-event', self.on_enter)
        self.connect('leave-notify-event', self.on_leave)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.get_style_context().add_class('panel')
        outer.set_margin_top(14)
        outer.set_margin_bottom(14)
        outer.set_margin_left(6)
        outer.set_margin_right(6)
        self.add(outer)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        outer.pack_start(header, False, False, 0)
        self.header = header
        self._header_opacity = 0.0
        self._header_timer = None
        header.set_opacity(0.0)

        textbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(label='共享桌面 · ' + HOST_LABEL)
        title.set_xalign(0)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.get_style_context().add_class('title')
        self.status = Gtk.Label(label='正在读取…')
        self.status.set_xalign(0)
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self.status.set_max_width_chars(1)
        self.status.get_style_context().add_class('subtitle')
        textbox.pack_start(title, False, False, 0)
        textbox.pack_start(self.status, False, False, 0)
        header.pack_start(textbox, True, True, 0)

        close = Gtk.Button(label='×')
        close.get_style_context().add_class('close')
        close.connect('clicked', lambda *_: self.destroy())
        header.pack_start(close, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.get_style_context().add_class('list')
        outer.pack_start(scroll, True, True, 0)
        self.scroll = scroll

        self.store = Gtk.ListStore(GdkPixbuf.Pixbuf, str)
        self.iconview = Gtk.IconView.new_with_model(self.store)
        self.iconview.set_pixbuf_column(0)
        self.iconview.set_text_column(1)
        # 文件名控制在两行内省略，参考窗口风格
        for cell in self.iconview.get_cells():
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property('wrap-mode', Pango.WrapMode.WORD_CHAR)
                cell.set_property('wrap-width', 50)
                cell.set_property('ellipsize', Pango.EllipsizeMode.END)
        # 两列排布，与上方参考窗口一致；item 宽度保证最小宽度请求低于窗口宽
        item_w = 68
        self.iconview.set_item_width(item_w)
        self.iconview.set_columns(2)
        self.iconview.set_spacing(8)
        self.iconview.set_row_spacing(6)
        self.iconview.set_column_spacing(2)
        self.iconview.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.iconview.get_style_context().add_class('iconview')
        self.iconview.connect('item-activated', self.on_icon_activated)
        self.iconview.connect('button-press-event', self.on_child_button_press)
        targets = [Gtk.TargetEntry.new('text/uri-list', 0, 0)]
        self.iconview.drag_dest_set(
            Gtk.DestDefaults.ALL, targets, Gdk.DragAction.COPY)
        self.iconview.connect('drag-data-received', self.on_drag_data_received)
        # 拖出：把选中项作为拖拽源，目的地（桌面/文件管理器）据此复制文件
        self.iconview.drag_source_set(
            Gdk.ModifierType.BUTTON1_MASK, targets, Gdk.DragAction.COPY)
        self.iconview.connect('drag-data-get', self.on_drag_data_get)
        self.iconview.connect('drag-begin', self.on_drag_begin)
        scroll.add(self.iconview)

        self.menu = Gtk.Menu()
        for label, handler in (
                ('打开', self.on_menu_open),
                ('重命名', self.on_menu_rename),
                ('删除', self.on_menu_delete),
                ('查看/复制路径', self.on_menu_path),
                ('属性', self.on_menu_properties)):
            item = Gtk.MenuItem(label=label)
            item.connect('activate', handler)
            self.menu.append(item)
        self.menu.show_all()
        self.connect('key-press-event', self.on_key_press)

        self.connect('destroy', self.on_destroy)
        self._bg_pixbuf = None
        self._wall_color = None
        self._last_wall = None
        self._stable_count = 0
        self._icon_cache = {}
        self.refresh()
        GLib.timeout_add_seconds(REFRESH_SECONDS, self.refresh)
        self.show_all()
        GLib.idle_add(self.apply_initial_geometry)
        # 截取壁纸并暗化，模拟半透明背景；壁纸变化时定期刷新
        GLib.timeout_add(600, self.delayed_capture)
        GLib.timeout_add_seconds(2, self.periodic_capture)

    def apply_initial_geometry(self):
        gdk_win = self.get_window()
        geom = Gdk.Geometry()
        geom.min_width = W
        geom.min_height = H
        geom.max_width = W
        geom.max_height = H
        self.set_geometry_hints(
            gdk_win, geom,
            Gdk.WindowHints.MIN_SIZE | Gdk.WindowHints.MAX_SIZE)
        if gdk_win is not None:
            gdk_win.move(X, Y)
            gdk_win.resize(W, H)
        self.set_resizable(False)
        self._ready_to_save = True
        return False

    def delayed_capture(self):
        old_ready = self._ready_to_save
        self._ready_to_save = False
        self.capture_background()
        self._ready_to_save = old_ready
        return False

    def periodic_capture(self):
        old_ready = self._ready_to_save
        self._ready_to_save = False
        self.capture_background()
        self._ready_to_save = old_ready
        return True

    def on_enter(self, widget, event):
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.fade_header(1.0)
        return False

    def on_leave(self, widget, event):
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.fade_header(0.0)
        return False

    def fade_header(self, target):
        if self._header_timer is not None:
            GLib.source_remove(self._header_timer)
            self._header_timer = None

        def step():
            current = self.header.get_opacity()
            step_size = 0.2
            if target > current:
                new = min(target, current + step_size)
            else:
                new = max(target, current - step_size)
            self.header.set_opacity(new)
            if abs(new - target) < 0.01:
                self.header.set_opacity(target)
                self._header_timer = None
                return False
            return True

        self._header_timer = GLib.timeout_add(16, step)
        return False

    def on_configure(self, widget, event):
        if not self._ready_to_save:
            return False
        try:
            self._pending_geometry = {
                'w': event.width,
                'h': event.height,
                'x': event.x,
                'y': event.y,
            }
        except Exception:
            return False
        if self._save_timer is not None:
            GLib.source_remove(self._save_timer)
        self._save_timer = GLib.timeout_add(500, self.delayed_save)
        return False

    def delayed_save(self):
        self._save_timer = None
        data = self._pending_geometry
        if data is None:
            return False
        data = dict(data)
        data['uri'] = URI
        try:
            os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
            with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump(data, f)
        except Exception:
            pass
        return False

    def on_destroy(self, widget):
        Gtk.main_quit()

    def on_child_button_press(self, widget, event):
        if event.button == 3:
            path_info = self.iconview.get_item_at_pos(
                int(event.x), int(event.y))
            path = path_info[0] if isinstance(path_info, tuple) and path_info else None
            if path is not None:
                self.iconview.select_path(path)
                self.iconview.set_cursor(path, None, False)
            self.menu.popup(None, None, None, None, event.button, event.time)
            return True
        return False

    def capture_background(self):
        """从窗口外侧采样壁纸颜色，暗化后填充背景（模拟半透明深色）。

        优化：用 Gdk 直接从 root window 读像素（纯内存、无子进程、无临时文件），
        并加多点采样与连续一致确认，避免活动窗口遮挡采样点导致背景乱跳。
        """
        try:
            screen = Gdk.Screen.get_default()
            root = screen.get_root_window()
            sw, sh = screen.get_width(), screen.get_height()

            # 采样窗口四角外侧（避开窗口自身），多点取中位数更抗局部遮挡
            samples = []
            for sx, sy in ((X - 5, Y - 5), (X + W + 5, Y - 5),
                           (X - 5, Y + H + 5), (X + W + 5, Y + H + 5),
                           (X - 5, Y + H // 2), (X + W + 5, Y + H // 2),
                           (X + W // 2, Y - 5), (X + W // 2, Y + H + 5)):
                if 0 <= sx < sw and 0 <= sy < sh:
                    pb = Gdk.pixbuf_get_from_window(root, sx, sy, 1, 1)
                    if pb is not None:
                        px = pb.get_pixels()
                        if len(px) >= 3:
                            samples.append((px[0], px[1], px[2]))
            if not samples:
                return False

            r = sorted(s[0] for s in samples)[len(samples) // 2]
            g = sorted(s[1] for s in samples)[len(samples) // 2]
            b = sorted(s[2] for s in samples)[len(samples) // 2]
            color = (r, g, b)

            # 连续两次采样一致才更新，过滤瞬时遮挡造成的跳变
            if color == getattr(self, '_last_wall', None):
                self._stable_count += 1
            else:
                self._last_wall = color
                self._stable_count = 1
            if self._stable_count < 2 and self._bg_pixbuf is not None:
                return False
            if color == getattr(self, '_wall_color', None):
                return False
            self._wall_color = color

            # 参考比例：窗口色 = 壁纸 × 0.77
            base = (int(r * 0.77), int(g * 0.77), int(b * 0.77))
            img = Image.new('RGB', (W, H), base)
            data = img.tobytes()
            self._bg_pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
                GLib.Bytes.new(data), GdkPixbuf.Colorspace.RGB, False, 8,
                W, H, W * 3)
            self.queue_draw()
        except Exception as e:
            print('capture_background failed:', e)
        return False

    def on_draw(self, widget, cr):
        w, h = self.get_size()
        radius = 18
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        cr.save()
        cr.new_sub_path()
        cr.arc(radius, radius, radius, math.pi, math.pi * 1.5)
        cr.arc(w - radius, radius, radius, math.pi * 1.5, math.pi * 2)
        cr.arc(w - radius, h - radius, radius, 0, math.pi * 0.5)
        cr.arc(radius, h - radius, radius, math.pi * 0.5, math.pi)
        cr.close_path()
        cr.clip()

        if self._bg_pixbuf is not None:
            Gdk.cairo_set_source_pixbuf(cr, self._bg_pixbuf, 0, 0)
            cr.paint()
        cr.restore()

        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(1)
        cr.new_sub_path()
        cr.arc(radius, radius, radius, math.pi, math.pi * 1.5)
        cr.arc(w - radius, radius, radius, math.pi * 1.5, math.pi * 2)
        cr.arc(w - radius, h - radius, radius, 0, math.pi * 0.5)
        cr.arc(radius, h - radius, radius, math.pi * 0.5, math.pi)
        cr.close_path()
        cr.stroke()
        return False

    def load_icon(self, icon_name, file_type):
        # 缓存 pixbuf，避免每次刷新重新加载图标
        key = (icon_name, file_type)
        if key in self._icon_cache:
            return self._icon_cache[key]
        theme = Gtk.IconTheme.get_default()
        if icon_name is None:
            icon_name = 'folder' if file_type == Gio.FileType.DIRECTORY else 'text-x-generic'
        try:
            pixbuf = theme.load_icon(icon_name, 36, 0)
        except Exception:
            try:
                pixbuf = theme.load_icon('text-x-generic', 36, 0)
            except Exception:
                pixbuf = None
        self._icon_cache[key] = pixbuf
        return pixbuf

    def refresh(self):
        try:
            f = Gio.File.new_for_uri(URI)
            enum = f.enumerate_children(
                'standard::name,standard::type,standard::icon,standard::content-type',
                Gio.FileQueryInfoFlags.NONE, None)
            items = []
            for info in enum:
                icon = info.get_icon()
                icon_name = None
                if isinstance(icon, Gio.ThemedIcon):
                    names = icon.get_names()
                    if names:
                        icon_name = names[0]
                items.append((info.get_name(), icon_name, info.get_file_type()))
            enum.close(None)
            items.sort(key=lambda item: item[0].lower())
        except Exception as exc:
            self.status.set_label(f'读取失败：{exc}')
            return True

        # 对比文件名，无变化则完全不重建，保留选中态和滚动位置
        new_names = [it[0] for it in items]
        old_names = [row[1] for row in self.store]
        if new_names == old_names:
            return True

        # 有变化：记住选中项和垂直滚动位置
        selected = self.selected_name()
        vadj = self.scroll.get_vadjustment()
        scroll_value = vadj.get_value() if vadj is not None else 0.0

        self.store.clear()
        selected_path = None
        for name, icon_name, file_type in items:
            pixbuf = self.load_icon(icon_name, file_type)
            if pixbuf is None:
                continue
            path = self.store.append([pixbuf, name])
            if selected is not None and name == selected:
                selected_path = path
        self.status.set_label(
            f'{len(items)} 项 · 图标视图 · 每 {REFRESH_SECONDS} 秒刷新')

        if selected_path is not None:
            self.iconview.select_path(selected_path)
            self.iconview.set_cursor(selected_path, None, False)

        # 布局完成后恢复滚动偏移
        def restore_scroll(value=scroll_value):
            adj = self.scroll.get_vadjustment()
            if adj is not None:
                upper = max(0.0, adj.get_upper() - adj.get_page_size())
                adj.set_value(min(value, upper))
            return False
        GLib.idle_add(restore_scroll)
        return True

    def on_icon_activated(self, iconview, path):
        name = self.store[path][1]
        self.open_name(name)

    def selected_name(self):
        paths = self.iconview.get_selected_items()
        if not paths:
            return None
        return self.store[paths[0]][1]

    def open_name(self, name):
        child = Gio.File.new_for_uri(URI).get_child(name)
        try:
            Gio.AppInfo.launch_default_for_uri(child.get_uri(), None)
        except Exception:
            pass

    def copy_item(self, src, dst):
        info = src.query_info('standard::type', Gio.FileQueryInfoFlags.NONE, None)
        if info.get_file_type() == Gio.FileType.DIRECTORY:
            try:
                dst.make_directory_with_parents(None)
            except GLib.Error:
                pass
            enum = src.enumerate_children(
                'standard::name', Gio.FileQueryInfoFlags.NONE, None)
            for child_info in enum:
                self.copy_item(
                    src.get_child(child_info.get_name()),
                    dst.get_child(child_info.get_name()))
            enum.close(None)
            return True
        return src.copy(dst, Gio.FileCopyFlags.OVERWRITE, None, None, None)

    def delete_item(self, gfile):
        info = gfile.query_info('standard::type', Gio.FileQueryInfoFlags.NONE, None)
        if info.get_file_type() == Gio.FileType.DIRECTORY:
            enum = gfile.enumerate_children(
                'standard::name', Gio.FileQueryInfoFlags.NONE, None)
            for child_info in enum:
                self.delete_item(gfile.get_child(child_info.get_name()))
            enum.close(None)
        gfile.delete(None)

    def rename_by_name(self, name):
        dialog = Gtk.Dialog(
            title='重命名', parent=self, flags=0,
            buttons=(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                     Gtk.STOCK_OK, Gtk.ResponseType.OK))
        entry = Gtk.Entry(text=name)
        entry.set_activates_default(True)
        dialog.get_content_area().pack_start(entry, True, True, 0)
        dialog.show_all()
        response = dialog.run()
        new_name = entry.get_text().strip()
        dialog.destroy()
        if response != Gtk.ResponseType.OK or not new_name or new_name == name:
            return
        base = Gio.File.new_for_uri(URI)
        try:
            base.get_child(name).move(
                base.get_child(new_name), Gio.FileCopyFlags.NONE,
                None, None, None)
        except Exception:
            pass
        self.refresh()

    def delete_by_name(self, name):
        dialog = Gtk.MessageDialog(
            self, 0, Gtk.MessageType.QUESTION, Gtk.ButtonsType.YES_NO,
            f'确定删除“{name}”吗？')
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.YES:
            return
        try:
            self.delete_item(Gio.File.new_for_uri(URI).get_child(name))
        except Exception:
            pass
        self.refresh()

    def on_menu_open(self, item):
        name = self.selected_name()
        if name:
            self.open_name(name)

    def on_menu_rename(self, item):
        name = self.selected_name()
        if name:
            self.rename_by_name(name)

    def on_menu_delete(self, item):
        name = self.selected_name()
        if name:
            self.delete_by_name(name)

    def copy_to_clipboard(self, text, status=None):
        """把文本写入系统剪贴板。"""
        try:
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            cb.set_text(text, -1)
            cb.store()
            if status is not None:
                status.set_label('已复制：' + text)
            return True
        except Exception as exc:
            if status is not None:
                status.set_label(f'复制失败：{exc}')
            return False

    def on_menu_path(self, item):
        """右键"查看/复制路径"：显示共享目录与当前项的完整路径，可一键复制。"""
        name = self.selected_name()
        base = Gio.File.new_for_uri(URI)
        target = base.get_child(name) if name else base

        rows = [('共享目录', base.get_uri())]
        if name:
            rows.append(('当前项完整路径', target.get_uri()))
        local_path = target.get_path()
        if local_path:
            rows.append(('本地路径（GVfs 挂载点）', local_path))

        dialog = Gtk.Dialog(
            title='路径信息', parent=self, flags=0,
            buttons=(Gtk.STOCK_CLOSE, Gtk.ResponseType.CLOSE))
        dialog.set_default_size(600, 60 + 58 * len(rows))
        box = dialog.get_content_area()
        box.set_spacing(4)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_left(12)
        box.set_margin_right(12)

        status = Gtk.Label(label='点「复制」按钮，或直接选中文本框按 Ctrl+C')
        status.set_xalign(0)
        status.set_ellipsize(Pango.EllipsizeMode.END)

        for title, value in rows:
            label = Gtk.Label(label=title)
            label.set_xalign(0)
            box.pack_start(label, False, False, 0)

            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            entry = Gtk.Entry(text=value)
            entry.set_editable(False)
            entry.set_hexpand(True)
            entry.set_can_focus(True)
            line.pack_start(entry, True, True, 0)
            btn = Gtk.Button(label='复制')
            btn.connect('clicked',
                        lambda b, v=value, s=status: self.copy_to_clipboard(v, s))
            line.pack_start(btn, False, False, 0)
            box.pack_start(line, False, False, 0)

        box.pack_start(status, False, False, 6)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def on_menu_properties(self, item):
        """右键"属性"：显示名称、类型、大小、修改时间、路径，并可复制路径。"""
        name = self.selected_name()
        if not name:
            return
        gfile = Gio.File.new_for_uri(URI).get_child(name)
        try:
            info = gfile.query_info(
                'standard::name,standard::type,standard::size,'
                'standard::content-type,time::modified',
                Gio.FileQueryInfoFlags.NONE, None)
        except Exception as exc:
            dlg = Gtk.MessageDialog(
                self, 0, Gtk.MessageType.ERROR, Gtk.ButtonsType.OK,
                f'无法读取属性：{exc}')
            dlg.run()
            dlg.destroy()
            return

        is_dir = info.get_file_type() == Gio.FileType.DIRECTORY
        type_name = '文件夹' if is_dir else (info.get_content_type() or '文件')
        size_text = '—' if is_dir else GLib.format_size(info.get_size())
        mtime = info.get_attribute_uint64('time::modified')
        if mtime:
            dt = GLib.DateTime.new_from_unix_utc(mtime)
            mod_text = dt.to_local().format('%Y-%m-%d %H:%M:%S')
        else:
            mod_text = '未知'
        uri = gfile.get_uri()
        local = gfile.get_path() or '—'

        rows = [
            ('名称', name),
            ('类型', type_name),
            ('大小', size_text),
            ('修改时间', mod_text),
            ('完整路径', uri),
            ('本地路径', local),
        ]
        dialog = Gtk.Dialog(
            title='属性', parent=self, flags=0,
            buttons=(Gtk.STOCK_CLOSE, Gtk.ResponseType.CLOSE))
        dialog.set_default_size(600, 100 + 34 * len(rows))
        box = dialog.get_content_area()
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_left(12)
        box.set_margin_right(12)

        grid = Gtk.Grid()
        grid.set_row_spacing(8)
        grid.set_column_spacing(10)
        for i, (key, value) in enumerate(rows):
            lb = Gtk.Label(label=key)
            lb.set_xalign(0)
            lb.get_style_context().add_class('dim-label')
            grid.attach(lb, 0, i, 1, 1)
            entry = Gtk.Entry(text=value)
            entry.set_editable(False)
            entry.set_hexpand(True)
            grid.attach(entry, 1, i, 1, 1)
        box.pack_start(grid, True, True, 0)

        status = Gtk.Label(label='文本框可直接选中按 Ctrl+C 复制')
        status.set_xalign(0)
        btn = Gtk.Button(label='复制完整路径')
        btn.connect('clicked',
                    lambda b, s=status: self.copy_to_clipboard(uri, s))
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hbox.pack_start(btn, False, False, 0)
        hbox.pack_start(status, True, True, 0)
        box.pack_start(hbox, False, False, 10)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def on_key_press(self, widget, event):
        name = self.selected_name()
        if not name:
            return False
        if event.keyval == Gdk.KEY_Delete:
            self.delete_by_name(name)
            return True
        if event.keyval == Gdk.KEY_F2:
            self.rename_by_name(name)
            return True
        return False

    def _dest_is_desktop(self, drag_context):
        """判断拖拽目标是否为 DDE 桌面窗口。"""
        try:
            dest = drag_context.get_dest_window()
            if dest is None:
                return False
            xid = dest.get_xid()
            out = subprocess.check_output(
                ['xprop', '-id', str(xid), 'WM_CLASS'],
                stderr=subprocess.DEVNULL, timeout=2).decode('utf-8', 'replace')
            return 'dde-desktop' in out
        except Exception:
            return False

    def on_drag_data_get(self, widget, drag_context, data, info, time):
        """拖出时按目标类型选择 URI 格式，实现复制出来。

        - DDE 桌面不接收 smb:// URI，但要 file:// URI（GVfs 本地挂载路径）
        - dde-file-manager 能接收 smb:// URI，但不接受指向 GVfs 挂载点的
          file:// URI，因此给它原始 smb:// URI
        """
        name = self.selected_name()
        if name is None:
            cursor = self.iconview.get_cursor()[0]
            if cursor is not None:
                name = self.store[cursor][1]
        if name is None:
            data.set_uris([])
            return
        gfile = Gio.File.new_for_uri(URI).get_child(name)
        if self._dest_is_desktop(drag_context):
            local_path = gfile.get_path()
            if local_path and os.path.exists(local_path):
                # 注意：不能用 Gio.File.new_for_path(local_path).get_uri()，
                # GVfs 会把挂载路径又转回 smb:// URI。必须手动构造 file://。
                uri = 'file://' + urllib.parse.quote(local_path, safe='/:,=')
            else:
                uri = gfile.get_uri()
        else:
            uri = gfile.get_uri()
        data.set_uris([uri])

    def on_drag_begin(self, widget, drag_context):
        """拖拽开始时用该项图标作为拖拽影像，视觉更直观。"""
        name = self.selected_name()
        if name is None:
            cursor = self.iconview.get_cursor()[0]
            if cursor is not None:
                name = self.store[cursor][1]
        if name is not None:
            for row in self.store:
                if row[1] == name and row[0] is not None:
                    Gtk.drag_source_set_icon_pixbuf(widget, row[0])
                    break

    def on_drag_data_received(self, widget, drag_context, x, y, data, info, time):
        uris = data.get_uris()
        if not uris:
            drag_context.finish(False, False, time)
            return
        base = Gio.File.new_for_uri(URI)
        copied = 0
        for uri in uris:
            src = Gio.File.new_for_uri(uri)
            name = src.get_basename()
            if not name:
                continue
            try:
                if self.copy_item(src, base.get_child(name)):
                    copied += 1
            except Exception:
                pass
        drag_context.finish(copied > 0, False, time)
        self.refresh()
        if copied:
            self.status.set_label(f'已复制 {copied} 项到共享桌面')

if __name__ == '__main__':
    SMBWindow()
    Gtk.main()
