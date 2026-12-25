#!/usr/bin/env /usr/bin/python3
"""安装 smb-desktop-window：挂载 SMB、写配置、生成桌面启动器。

用法:
    setup_desktop.py --uri=smb://host/share/path [--name=default]
                     [--size=230x520] [--pos=1679,342]
                     [--launcher=~/Desktop/共享桌面窗口.desktop]
                     [--script=<smb_transparent_window.py 绝对路径>]

不带 --launcher 时只挂载 + 写配置。带 --launcher 时额外生成一个 .desktop
启动器，其 Exec 先 `gio mount` 再启动窗口，解决隔夜/重启后 GVfs 挂载掉线。
"""
import argparse
import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SCRIPT = os.path.join(SCRIPT_DIR, 'smb_transparent_window.py')


def gio_mount(uri):
    r = subprocess.run(['gio', 'mount', uri],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ok = r.returncode == 0
    if not ok:
        msg = (r.stderr or r.stdout).decode('utf-8', 'replace').strip()
        print('  gio mount 提示:', msg or '已挂载或无需密码')
    else:
        print('  已挂载:', uri)
    return ok


def write_config(name, uri, size, pos):
    path = os.path.expanduser('~/.config/smb_desktop_window.%s.json' % name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    w, h = (int(v) for v in size.lower().split('x'))
    x, y = (int(v) for v in pos.split(','))
    data = {'w': w, 'h': h, 'x': x, 'y': y, 'uri': uri}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    print('  配置写入:', path, data)
    return path


def make_launcher(launcher_path, uri, name, script):
    launcher_path = os.path.expanduser(launcher_path)
    os.makedirs(os.path.dirname(launcher_path), exist_ok=True)
    display_name = os.path.splitext(os.path.basename(launcher_path))[0]
    entry = (
        '[Desktop Entry]\n'
        'Type=Application\n'
        'Name={name}\n'
        'Comment=SMB 共享目录透明悬浮窗\n'
        'Exec=/bin/sh -c "gio mount \'{uri}\' >/dev/null 2>&1; '
        'exec /usr/bin/python3 \'{script}\' --uri=\'{uri}\' --name=\'{prof}\'"\n'
        'Icon=folder\n'
        'Terminal=false\n'
        'Categories=Network;\n'
        'StartupNotify=true\n'
    ).format(name=display_name, uri=uri, script=script, prof=name)
    with open(launcher_path, 'w', encoding='utf-8') as f:
        f.write(entry)
    os.chmod(launcher_path, 0o755)
    # UOS/DDE 桌面需要标记为可信才能双击运行
    subprocess.run(['gio', 'set', launcher_path,
                    'metadata::trusted', 'true'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print('  启动器生成:', launcher_path)
    return launcher_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--uri', required=True)
    ap.add_argument('--name', default='default')
    ap.add_argument('--size', default='230x520')
    ap.add_argument('--pos', default='1679,342')
    ap.add_argument('--launcher', default=None)
    ap.add_argument('--script', default=DEFAULT_SCRIPT)
    a = ap.parse_args()

    print('安装 smb-desktop-window:')
    gio_mount(a.uri)
    write_config(a.name, a.uri, a.size, a.pos)
    if a.launcher:
        make_launcher(a.launcher, a.uri, a.name, a.script)
    print('完成。双击启动器或运行 smb_transparent_window.py --name=%s 打开窗口。'
          % a.name)


if __name__ == '__main__':
    main()
