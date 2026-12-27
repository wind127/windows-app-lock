"""Window Guard · ZoneDeck edition. Local fork using Gexos/Window Guard 0.6.1 (MIT)."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import queue
import sys
import threading
from time import monotonic
from math import ceil
import tkinter as tk
from tkinter import ttk, messagebox

import window_guard as wg
from desktop_windows import DesktopWindows
from guard_history import History
from protection import Protection
from zone_status import ZoneWatcher, read_status

from app_icons import load_app_icon
from guard_picker import choose_app
from guard_ui import (Theme, StatusTable, ACCENT, BG, PAPER, DIM, INK, GREEN, RED,
                      AMBER, SOFT, LINE, RAIL, icons_ready)

TITLE='Window Guard · ZoneDeck 联动版'
VERSION='1.3.0'
DENY={'explorer.exe','windowguard.exe','windowguardzd.exe','zonedeck.exe','config.exe',
      'taskmgr.exe','winlogon.exe','dwm.exe','csrss.exe','shellexperiencehost.exe','applicationframehost.exe',
      'powershell.exe','pwsh.exe','cmd.exe','conhost.exe','sihost.exe','systemsettings.exe','securityhealthsystray.exe'}


def read_json(path):
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict):
        raise ValueError('配置格式错误')
    return data


def save_json(path, data):
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix('.pending')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(tmp,path)


def load_local(folder, source):
    dest=folder/'config.json'
    data=read_json(dest) if dest.exists() else (read_json(source) if source.is_file() else {})
    apps=[]
    seen=set()
    for ref in data.get('protected_apps',[]):
        name=ref['name']
        key=name.casefold()
        if Path(name).name!=name or not key.endswith('.exe') or key in DENY or key in seen:
            continue
        seen.add(key)
        apps.append({'name':name,'path':ref.get('path','')})
    pin=data.get('pin')
    if pin is not None and not (isinstance(pin,dict) and {'salt','hash','iterations'}<=pin.keys()):
        raise ValueError('PIN 配置异常，请先核实原版设置。')
    config={'pin':pin,'protected_apps':apps}
    if not dest.exists():
        save_json(dest,config)
    return config


def handoff_profile(config, expected):
    if not expected or not config.get('pin') or {a['name'].casefold() for a in config['protected_apps']}!=expected:
        raise ValueError('需要核对原版设置')
    return True


def prepare(folder):
    """Verify the user's existing companion config before a one-time upgrade, without displaying it."""
    if not wg.CONFIG_FILE.is_file():
        return 6
    original=read_json(wg.CONFIG_FILE)
    expected={a['name'].casefold() for a in original['protected_apps']}
    handoff_profile(original,expected)
    preview=DesktopWindows(original['protected_apps'])
    preview.snapshot()
    matching={app.casefold() for app in preview.running}
    if matching!=expected:
        return 7
    for name in preview.running:
        if not any(preview.accepts(name,0,pid) for pid,app in preview._pids.items() if app==name):
            return 8
    if not any(read_status(300) for _ in range(3)):
        return 9
    local=load_local(folder,wg.CONFIG_FILE)
    handoff_profile(local,expected)
    def paths(config):
        return {a['name'].casefold():wg.norm(a.get('path') or '') for a in config['protected_apps']}
    return 0 if local['pin']==original['pin'] and paths(local)==paths(original) else 10


def center(win, width, height):
    scale=max(1,win.winfo_fpixels('1i')/96)
    width=min(int(width*scale),win.winfo_screenwidth()-30)
    height=min(int(height*scale),win.winfo_screenheight()-70)
    x=max(0,(win.winfo_screenwidth()-width)//2)
    y=max(0,(win.winfo_screenheight()-height)//2-20)
    win.geometry(f'{width}x{height}+{x}+{y}')


class LinkedGuard:
    def __init__(self,root,folder,cfg,watcher,windows,tray=True):
        self.root,self.folder,self.cfg=root,Path(folder),cfg
        self.watcher,self.windows=watcher,windows
        self.history=History(self.folder/'history')
        self.lock_path=self.folder/'state.json'
        self.closing=False
        self.tray=None
        self.jobs=queue.SimpleQueue()
        self.prompt=self.pin_entry=self.current=None
        self.last_zone=None
        self.last_running=set()
        self.warning=''
        self._busy=False
        self._paint=True
        self._dirty_history=True
        self._last_scan=0.0
        self.epoch=0
        self.guard=Protection([a['name'] for a in cfg['protected_apps']],cfg.get('pin'),
                              windows,self.record,self.persist)
        self.setup_ui()
        if tray:
            self.setup_tray()
        self.root.protocol('WM_DELETE_WINDOW',self.hide_main)
        if not self.windows.start():
            self.warning='系统窗口通知不可用，已采用轮询。'
        self.windows.snapshot()
        self.last_running=self.windows.running.copy()
        self.watcher.start()
        if self.lock_path.exists() and self.guard.pin:
            armed=read_json(self.lock_path).get('armed',[])
            remain=[x for x in self.guard.apps if x in armed]
            if remain:
                self.guard.lock(remain)
        self.refresh()
        self.timer=self.root.after(25,self.tick)

    def persist(self,armed):
        try:
            save_json(self.lock_path,{'armed':sorted(armed)})
        except OSError:
            self.warning='无法保存锁定状态。退出后状态可能丢失。'
        self._paint=True

    def record(self,app,action,result):
        if not self.history.record(app,action,result):
            self.warning='本次记录写入失败，请检查磁盘空间和目录权限。'
        if result=='遮挡失败':
            self.warning='有窗口未能隐藏，请检查应用权限。'
        self._dirty_history=True
        self._paint=True

    def setup_ui(self):
        root = self.root
        root.title(TITLE)
        wg.apply_window_icon(root)
        root.configure(bg=BG)
        self.view = v = Theme(root)
        p = v.px
        center(root, 856, 548)
        root.minsize(min(p(748), root.winfo_screenwidth()-32),
                     min(p(480), root.winfo_screenheight()-80))

        rail = ttk.Frame(root, style='Rail.TFrame', width=p(188))
        rail.pack(side='left', fill='y')
        rail.pack_propagate(False)
        tk.Frame(root, bg=LINE, width=1).pack(side='left', fill='y')
        brand = ttk.Frame(rail, style='Rail.TFrame')
        brand.pack(fill='x', padx=p(16), pady=(p(24), p(28)))
        v.label(brand, image=v.icon('shield', PAPER, 36, ACCENT), bg=RAIL).pack(side='left', padx=(0,p(8)))
        v.label(brand, 'Window Guard', 14, INK, True, RAIL).pack(anchor='w')
        v.label(brand, f'v{VERSION}', 12, DIM, bg=RAIL).pack(anchor='w')
        self.navigation = []
        for i, (label, icon) in enumerate((('保护应用','apps'), ('触发记录','clock'))):
            button = v.button(rail, label, lambda i=i: self.book.select(i), 'Rail', icon)
            button.pack(fill='x', padx=p(12), pady=p(2))
            self.navigation.append(button)
        self.indicator = tk.Frame(rail, bg=ACCENT)
        tools = ttk.Frame(rail, style='Rail.TFrame')
        tools.pack(side='bottom', fill='x', padx=p(12), pady=p(16))
        self.connection = v.label(tools, size=12, bg=RAIL, compound='left')
        self.connection.pack(anchor='w', padx=p(12), pady=p(12))
        tk.Frame(tools, height=1, bg=LINE).pack(fill='x', padx=p(4), pady=(0,p(8)))
        self.pin_button = v.button(tools, '设置 PIN', self.set_pin, 'Rail', 'key')
        self.pin_button.pack(fill='x')
        self.tray_button = v.button(tools, '收起到托盘', self.hide_main, 'Rail', 'tray')
        self.tray_button.pack(fill='x')
        self.exit_button = v.button(tools, '退出', self.exit_checked, 'Rail', 'power')
        self.exit_button.pack(fill='x')

        main = ttk.Frame(root, padding=(p(24),p(22),p(24),p(16)))
        main.pack(fill='both', expand=True)
        self.status = tk.StringVar()
        self.status_label = v.label(main, size=12, color=DIM, textvariable=self.status,
                                    justify='left', compound='left', wraplength=p(470))
        self.status_label.pack(side='bottom', fill='x', pady=(p(14),0))
        self.book = ttk.Notebook(main, takefocus=False)
        self.book.pack(fill='both', expand=True)
        rules, events = ttk.Frame(self.book), ttk.Frame(self.book)
        self.book.add(rules, text='保护应用')
        self.book.add(events, text='触发记录')
        self.book.bind('<<NotebookTabChanged>>', self._page_changed)

        header = ttk.Frame(rules)
        header.pack(fill='x', pady=(0,p(16)))
        v.label(header, '保护应用', 24, INK, True).pack(side='left')
        self.add_button = v.button(header, '添加应用', self.add, 'Outline', 'plus')
        self.add_button.pack(side='right')

        summary = ttk.Frame(rules, style='Banner.TFrame', padding=p(16))
        summary.pack(fill='x', pady=(0,p(16)))
        self.lock_button = v.button(summary, '立即静默上锁', self.manual_lock, 'Lock', 'lock')
        self.lock_button.pack(side='right', padx=(p(8),0))
        v.label(summary, image=v.icon('shield', ACCENT, 44, PAPER), bg=SOFT).pack(
            side='left', padx=(0,p(12)))
        self.state = tk.StringVar()
        v.label(summary, size=17, color=GREEN, bold=True, bg=SOFT, textvariable=self.state).pack(anchor='w')
        self.instructions = v.label(summary, size=13, color=DIM, bg=SOFT)
        self.instructions.pack(anchor='w', pady=(p(4),0))
        panel = ttk.Frame(rules, style='Panel.TFrame', padding=(p(12),p(12)))
        panel.pack(fill='both', expand=True)
        actions = ttk.Frame(panel, style='Paper.TFrame')
        actions.pack(side='bottom', fill='x', pady=(0,p(2)))
        tk.Frame(panel, bg=LINE, height=1).pack(side='bottom', fill='x', pady=(0,p(12)))
        self.selection_hint = v.label(actions, size=12, color=DIM, bg=PAPER)
        self.selection_hint.pack(side='left', padx=p(6))
        self.unlock_button = v.button(actions, '解锁所选应用', self.unlock_selected, 'Normal', 'unlock')
        self.unlock_button.pack(side='right')
        self.remove_button = v.button(actions, '移除', self.remove, 'Remove', 'remove')
        self.remove_button.pack(side='right', padx=(0,p(8)))
        self.apps_list = StatusTable(panel, v, activate=self.unlock_selected)
        self.apps_list.bind('<<TreeviewSelect>>', self.refresh_buttons, add='+')

        header = ttk.Frame(events)
        header.pack(fill='x', pady=(0,p(6)))
        v.label(header, '触发记录', 24, INK, True).pack(side='left')
        self.history_button = v.button(header, '打开日志目录', self.open_history, 'Outline', 'folder')
        self.history_button.pack(side='right')
        v.label(events, '近 30 天内的最新 200 条记录，按本地时间倒序排列。', 13, DIM).pack(
            anchor='w', pady=(0,p(16)))
        log = ttk.Frame(events, style='Panel.TFrame', padding=p(12))
        log.pack(fill='both', expand=True)
        filters = ttk.Frame(log, style='Paper.TFrame')
        filters.pack(fill='x', pady=(0,p(12)))
        self.filters = {}
        self.result_filter = '全部'
        self.recent_events = []
        for key in ('全部','成功','失败','已取消'):
            button = v.button(filters, key, lambda key=key: self.filter_events(key), 'Filter')
            button.pack(side='left', padx=(0,p(4)))
            self.filters[key] = button
        self.match_count = v.label(filters, size=12, color=DIM, bg=PAPER)
        self.match_count.pack(side='right', padx=p(8))
        self.history_list = StatusTable(log, v, history=True)
        self._request_icons(self.cfg['protected_apps'])

    def _page_changed(self, event=None):
        page = self.book.index('current')
        v = self.view
        for i, button in enumerate(self.navigation):
            active = page == i
            icon = v.icon(('apps','clock')[i], GREEN if active else INK, 20, gap=10)
            button.configure(style='Current.TButton' if active else 'Rail.TButton', image=icon)
        self.indicator.place(in_=self.navigation[page], x=0, rely=.5, anchor='w',
                             width=v.px(3), height=v.px(20))
        self.indicator.lift()
        self.refresh()

    def filter_events(self, key, reset=True):
        self.result_filter = key
        for label, button in self.filters.items():
            button.configure(style='Selected.TButton' if key == label else 'Filter.TButton')
        rows = [r for r in self.recent_events if key == '全部' or r['result'] == key]
        self.match_count.configure(text=f'{len(rows)} 条')
        self.history_list.empty_text = '暂无触发记录' if key == '全部' else '没有符合筛选条件的记录'
        self.history_list.show_events(rows)
        if reset:
            self.history_list.yview_moveto(0)

    def _request_icons(self, apps):
        # Resource I/O stays off the protection loop. Only Tk's thread builds PhotoImages.
        requests = [(a['name'], a.get('path')) for a in apps if a.get('path')]
        if not requests:
            return
        size, jobs = min(96, self.view.px(48)), self.jobs
        def load():
            for name, path in requests:
                image = load_app_icon(path, size)
                if image is not None:
                    jobs.put(('icon', name, path, image))
        threading.Thread(target=load, daemon=True).start()

    @staticmethod
    def _enable(button,enabled):
        button.state(['!disabled'] if enabled else ['disabled'])
        button.configure(cursor='hand2' if enabled else 'arrow')

    def refresh_buttons(self,event=None):
        selected=self.apps_list.selection()
        name=selected[0] if selected else None
        self.selection_hint.configure(text='已选择 1 个应用' if name else
            '选择应用可解锁或移除' if self.guard.apps else '点击「添加应用」开始设置')
        self._enable(self.remove_button,name in self.guard.apps)
        self._enable(self.unlock_button,name in self.guard.armed)
        self._enable(self.lock_button,bool(self.guard.apps and self.guard.pin))
        self.pin_button.configure(text='更改 PIN' if self.guard.pin else '设置 PIN')

    def refresh(self):
        if self.closing:
            return
        self._paint=False
        online=self.last_zone is not None
        color=GREEN if online else AMBER
        self.connection.configure(text=' ZoneDeck 已连接' if online else ' 等待 ZoneDeck 连接',
                                  image=self.view.icon('dot',color,12),fg=color)
        self.state.set(f'已上锁 {len(self.guard.armed)} / {len(self.guard.apps)}')
        if not self.guard.pin:
            self.state.set('先设置 PIN')
            hint = '设置后即可在隐藏工作区时自动上锁。'
        elif not self.guard.apps:
            self.state.set('添加要保护的应用')
            hint = '从正在运行的程序中选择。'
        elif online:
            hint = '隐藏时自动上锁，再次打开时验证 PIN。'
        else:
            hint = '等待连接时，也可以手动上锁。'
        self.instructions.configure(text=hint)
        self.apps_list.show_apps(self.guard,self.windows.running)
        self.refresh_buttons()
        if self._dirty_history and self.book.index('current')==1:
            self._dirty_history=False
            self.recent_events = self.history.recent()
            self.filter_events(self.result_filter, reset=False)
        if not self.guard.pin:
            msg='请先设置 PIN，再使用静默上锁。'
        elif not online:
            msg='未连接 ZoneDeck。已上锁的应用仍受保护。'
        elif not self.guard.apps:
            msg='打开要保护的程序，然后选择「添加应用」。'
        elif self.book.index('current')==1:
            msg='记录仅保存在本机，不含 PIN 或窗口标题。'
        else:
            msg='按 ZoneDeck 隐藏热键或双击鼠标中键即可上锁。'
        self.status.set(' '+(self.warning or msg))
        tone=RED if self.warning else DIM
        self.status_label.configure(fg=tone,image=self.view.icon('info',tone,16))

    def setup_tray(self):
        if not wg.pystray:
            self.warning='托盘组件不可用，请保持窗口打开。'
            return
        menu=wg.pystray.Menu
        item=wg.pystray.MenuItem
        self.tray=wg.pystray.Icon('WindowGuardZD',wg.tray_image(),TITLE,menu(
            item('打开联动版',lambda:self.jobs.put('show'),default=True),
            item('立即静默上锁',lambda:self.jobs.put('lock')),
            item('触发记录',lambda:self.jobs.put('history')),
            item('退出',lambda:self.jobs.put('exit'))))
        def run():
            try:
                self.tray.run()
            except Exception:
                self.jobs.put('no_tray')
        threading.Thread(target=run,daemon=True,name='GuardTray').start()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.refresh()

    def hide_main(self):
        if self.tray and self.tray.visible:
            self.root.withdraw()
        else:
            self.root.iconify()

    def open_history(self):
        self.history.folder.mkdir(parents=True,exist_ok=True)
        os.startfile(self.history.folder)

    def _dispatch(self,job):
        if job=='no_tray':
            self.tray=None
            self.warning='托盘暂不可用，已显示主界面。'
            self.show()
        elif isinstance(job, tuple) and job[0]=='icon':
            _, name, path, image = job
            if any(a['name']==name and a.get('path')==path for a in self.cfg['protected_apps']):
                self.view.set_app_icon(name, image)
                if self.prompt is not None and name == self.current:
                    self.prompt_icon.configure(image=self.view.app_icon(name, 48))
                self._paint = True
        elif job=='show':
            self.show()
        elif job=='history':
            self.book.select(1)
            self.show()
        elif job=='lock':
            self.manual_lock()
        elif job=='exit':
            self.exit_checked()

    def manual_lock(self):
        self.windows.snapshot()
        self.guard.lock()
        self.update_prompt()
        if self.guard.pin and self.tray:
            self.hide_main()

    def tick(self):
        if self.closing:
            return
        try:
            if not self.jobs.empty():
                self.root.after_idle(self._dispatch,self.jobs.get_nowait())
            snapshots=self.watcher.drain()
            scan_due=monotonic()-self._last_scan>=.13
            if snapshots or scan_due or self.windows.events:
                self._last_scan=monotonic()
                visible=self.windows.snapshot()
                for name in self.windows.hide_failures:
                    self.record(name,'窗口保护','遮挡失败')
                for state in snapshots:
                    self.last_zone=state
                    self._paint=True
                    rising=state and state['hidden'] and not self.guard._last_hidden
                    self.guard.zone(state,self.windows.early_requests() if rising else None)
                    if rising:
                        visible={}
                        if self.tray and self.guard.pin:
                            self.hide_main()
                if self.last_running!=self.windows.running:
                    for app in self.last_running-self.windows.running:
                        if app in self.guard.apps:
                            self.guard.closed(app)
                    self.last_running=self.windows.running.copy()
                    self._paint=True
                for app,refs in visible.items():
                    self.guard.observe(app,refs)
            self.update_prompt()
            if self._paint and self.root.state()=='normal':
                self.refresh()
        except (OSError,ValueError,tk.TclError,RuntimeError,KeyError) as error:
            self.warning='监控异常，请检查联动状态。'
            self.status.set(self.warning)
            if not getattr(self,'_reported_error',False):
                self.record('系统','运行状态','监控异常')
                self._reported_error=True
        finally:
            if not self.closing:
                self.timer=self.root.after(32,self.tick)

    def _close_prompt(self):
        if self.prompt is not None:
            self.pin_entry.delete(0,'end')
            self.prompt.destroy()
        self.current=self.prompt=self.pin_entry=None

    def update_prompt(self):
        target=self.guard.pending[0] if self.guard.pending else None
        if self.current!=target or self.epoch!=self.guard.revision:
            self._close_prompt()
            self.epoch=self.guard.revision
        if target is not None and self.prompt is None and not self._busy:
            self.current=target
            w=self.prompt=wg.new_window(self.root)
            w.title('验证身份 · Window Guard')
            w.resizable(False,False)
            w.attributes('-topmost',True)
            w.protocol('WM_DELETE_WINDOW',self.dismiss)
            v=self.view
            p=v.px
            w.configure(bg=PAPER)
            frame = ttk.Frame(w, style='Paper.TFrame', padding=(p(28),p(24),p(28),p(18)))
            frame.pack(fill='both', expand=True)
            self.prompt_icon = v.label(frame, image=v.app_icon(target, 48), bg=PAPER)
            self.prompt_icon.pack()
            v.label(frame, target, 19, INK, True, PAPER, wraplength=p(334),
                    justify='center').pack(pady=(p(12),p(6)))
            v.label(frame, '输入 Window Guard PIN 以解锁此应用', 13, DIM, bg=PAPER).pack()
            self.pin_entry = ttk.Entry(frame, style='Guard.TEntry', show='●',
                                       font=v.font(18), justify='center')
            self.pin_entry.pack(fill='x', pady=(p(18),p(8)))
            self.auth_text = tk.StringVar(value='只解锁当前应用。')
            self.auth_label = v.label(frame, textvariable=self.auth_text, size=13, color=DIM,
                                      bg=PAPER, wraplength=p(332), justify='center', anchor='center')
            self.auth_label.pack(fill='x')
            tk.Frame(w, height=1, bg=LINE).pack(fill='x')
            actions = ttk.Frame(w, padding=(p(28),p(16)))
            actions.pack(fill='x')
            actions.columnconfigure((0,1), weight=1, uniform='action')
            self.cancel_button = v.button(actions, '取消', self.dismiss, 'Outline')
            self.cancel_button.grid(row=0, column=0, sticky='ew', padx=(0,p(6)))
            self.confirm = v.button(actions, '解锁', self.submit, 'Main', 'unlock')
            self.confirm.grid(row=0, column=1, sticky='ew', padx=(p(6),0))
            w.bind('<Return>',lambda e:self.submit())
            w.bind('<Escape>',lambda e:self.dismiss())
            w.update_idletasks()
            center(w,396,ceil(w.winfo_reqheight()/v.scale))
            self.pin_entry.focus_set()
        if self.prompt is not None:
            seconds=ceil(self.guard.until-monotonic())
            if seconds>0:
                self.auth_label.configure(fg=AMBER)
                self.auth_text.set(f'尝试次数过多，请在 {seconds} 秒后重试。')
                self.confirm.state(['disabled'])
            elif self.confirm.instate(['disabled']):
                self.auth_label.configure(fg=DIM)
                self.confirm.state(['!disabled'])
                self.auth_text.set('可以重新输入 PIN。')

    def submit(self):
        if not self.current or self.guard.until>monotonic():
            return
        code=self.pin_entry.get()
        self.pin_entry.delete(0,'end')
        result=self.guard.verify(self.current,code)
        if result!='成功':
            self.auth_label.configure(fg=RED)
            self.auth_text.set('PIN 不正确，应用仍处于锁定状态。')
            self.pin_entry.focus_set()
        self.update_prompt()

    def dismiss(self):
        if self.current:
            self.guard.cancel(self.current)
        self.update_prompt()

    def unlock_selected(self):
        selection=self.apps_list.selection()
        if selection and selection[0] in self.guard.armed:
            self.guard.request(selection[0],manual=True)
            self.update_prompt()
        else:
            self.status.set('请先选中一个已上锁的应用。')

    def authorize(self):
        if not self.guard.pin:
            return True
        if self.guard.until>monotonic():
            self.status.set('尝试次数过多，请稍后重试。')
            return False
        self._busy=True
        try:
            secret=self.ask_pin('验证身份','请输入当前 Window Guard PIN。')
            if secret is None:
                self.record('系统','身份验证','已取消')
                return False
            if self.guard.authenticate('系统',secret)!='成功':
                messagebox.showwarning(TITLE,'PIN 不正确或尝试过于频繁。',parent=self.root)
                return False
            return True
        finally:
            self._busy=False

    def save_cfg(self,**changes):
        data={**self.cfg,**changes}
        try:
            save_json(self.folder/'config.json',data)
        except OSError:
            messagebox.showerror(TITLE,'保存失败，请检查目录权限。',parent=self.root)
            return False
        self.cfg=data
        self._paint=True
        return True

    def set_pin(self):
        if not self.authorize():
            return
        first=self.ask_pin('设置新 PIN','请输入 4 至 12 位数字。')
        if first is None:
            return
        if not first.isascii() or not first.isdigit() or not 4<=len(first)<=12:
            messagebox.showwarning(TITLE,'PIN 必须为 4 至 12 位数字。',parent=self.root)
            return
        confirm=self.ask_pin('确认新 PIN','请再输入一次刚才设置的 PIN。')
        if confirm!=first:
            messagebox.showwarning(TITLE,'两次输入不一致，未保存。',parent=self.root)
            return
        pin=wg.make_pin(first)
        if self.save_cfg(pin=pin):
            self.guard.pin=pin
            self.status.set('已更新本地联动版 PIN。')
            if self.last_zone and self.last_zone['hidden']:
                self.manual_lock()

    def ask_pin(self,title,description):
        """Keep management prompts modal, like the standard Tk password dialog."""
        v=self.view
        p=v.px
        w=wg.new_window(self.root)
        w.withdraw()
        w.transient(self.root)
        w.title('Window Guard')
        w.resizable(False,False)
        w.configure(bg=PAPER)
        body=ttk.Frame(w,style='Paper.TFrame',padding=(p(24),p(21)))
        body.pack(fill='both',expand=True)
        v.label(body,title,18,INK,True,bg=PAPER).pack(anchor='w')
        v.label(body,description,13,DIM,bg=PAPER).pack(anchor='w',pady=(p(6),p(14)))
        field=ttk.Entry(body,style='Guard.TEntry',show='●',font=v.font(17),justify='center')
        field.pack(fill='x')
        row=ttk.Frame(body,style='Paper.TFrame')
        row.pack(fill='x',pady=(p(20),0))
        result=None
        def accept():
            nonlocal result
            result=field.get()
            field.delete(0,'end')
            w.destroy()
        v.button(row,'取消',w.destroy).pack(side='left',expand=True,fill='x',padx=(0,p(6)))
        v.button(row,'确认',accept,'Primary').pack(side='right',expand=True,fill='x',padx=(p(6),0))
        w.bind('<Escape>',lambda e:w.destroy())
        w.bind('<Return>',lambda e:accept())
        w.update_idletasks()
        center(w,386,ceil(body.winfo_reqheight()/v.scale))
        w.deiconify()
        w.wait_visibility()
        w.grab_set()
        field.focus_set()
        self.root.wait_window(w)
        return result

    def add(self):
        if not self.authorize():
            return
        skip = DENY | {name.casefold() for name in self.guard.apps} | {Path(sys.executable).name.casefold()}
        choose_app(self.root, self.view, skip, self.add_app)

    def add_app(self,name,path):
        key=name.casefold()
        if not key.endswith('.exe') or key in DENY or key==Path(sys.executable).name.casefold():
            messagebox.showwarning(TITLE,'此程序属于系统或保护工具，请选择普通应用。',parent=self.root)
            return
        if key in {n.casefold() for n in self.guard.apps}:
            self.status.set('此程序已在保护列表中。')
            return
        if self.save_cfg(protected_apps=self.cfg['protected_apps']+[dict(name=name,path=path)]):
            self.guard.apps.append(name)
            self._request_icons([dict(name=name,path=path)])
            self.windows.configure(self.cfg['protected_apps'])
            if self.guard.armed or self.last_zone and self.last_zone['hidden']:
                self.windows.snapshot()
                self.guard.lock([name])

    def remove(self):
        sel=self.apps_list.selection()
        if not sel or not self.authorize():
            return
        app=sel[0]
        if not messagebox.askyesno(TITLE,f'移除 {app} 的保护并恢复由本程序收起的窗口？',parent=self.root):
            return
        if self.save_cfg(protected_apps=[a for a in self.cfg['protected_apps'] if a['name']!=app]):
            self.guard.release(app)
            self.guard.apps.remove(app)
            self.view.forget_app(app)
            self.guard.once_protected.discard(app)
            self.windows.configure(self.cfg['protected_apps'])
            self.update_prompt()

    def exit_checked(self):
        self.show()
        if self.authorize():
            self.shutdown()

    def shutdown(self):
        if self.closing:
            return
        self.closing=True
        self.root.after_cancel(self.timer)
        self._close_prompt()
        self.windows.close()
        self.watcher.close()
        for app,refs in self.guard.held.items():
            for ref in refs:
                self.windows.restore(app,ref)
        if self.tray:
            self.tray.stop()
        self.root.destroy()



class Instance:
    """A second start asks the existing process to show its dashboard."""
    def __init__(self,name=r'Local\WindowGuardZD.v1.Show'):
        k=wg.kernel32
        k.CreateEventW.argtypes=[ct.c_void_p,wt.BOOL,wt.BOOL,wt.LPCWSTR]
        k.CreateEventW.restype=wt.HANDLE
        k.SetEvent.argtypes=[wt.HANDLE]
        k.WaitForSingleObject.argtypes=[wt.HANDLE,wt.DWORD]
        ct.set_last_error(0)
        self.handle=k.CreateEventW(None,False,False,name)
        if not self.handle:
            raise ct.WinError(ct.get_last_error())
        self.primary=ct.get_last_error()!=183
        if not self.primary:
            k.SetEvent(self.handle)

    def wake(self):
        return wg.kernel32.WaitForSingleObject(self.handle,0)==0

    def __enter__(self):
        return self

    def __exit__(self,*args):
        wg.kernel32.CloseHandle(self.handle)


def main():
    folder=wg.program_dir()/'data'
    if '--prepare' in sys.argv:
        try:
            return prepare(folder)
        except (ValueError,TypeError,OSError,KeyError):
            return 11
    if '--check' in sys.argv:
        # Read-only installation check. Neither loading nor saving a real profile is needed.
        if (not wg.pystray or not wg.tray_image() or not icons_ready()
                or not wg.resource_path('assets/window_guard.ico').is_file()):
            return 2
        if '--require-zone' in sys.argv and not any(read_status(300) for _ in range(3)):
            return 3
        return 0
    with Instance() as instance:
        if not instance.primary:
            return 0
        try:
            ct.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError,OSError):
            pass
        ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID('WindowGuard.ZoneDeck.Local')
        root=tk.Tk()
        root.withdraw()
        if any(p['name'].casefold()=='windowguard.exe' for p in wg.processes().values()):
            messagebox.showwarning(TITLE,'官方版 Window Guard 正在运行。请先从它的托盘菜单退出，再启动联动版。',parent=root)
            root.destroy()
            return 4
        try:
            cfg=load_local(folder,wg.CONFIG_FILE)
            ui=LinkedGuard(root,folder,cfg,ZoneWatcher(),DesktopWindows(cfg['protected_apps']))
            if '--handoff' in sys.argv and not ui.guard.armed:
                live=read_status(250)
                if live and live['hidden']:
                    ui.guard._last_hidden=True
        except (ValueError,OSError,KeyError,TypeError,tk.TclError):
            messagebox.showerror(TITLE,'无法读取或保存本地配置，请检查数据目录和应用配置。未覆盖损坏的文件。',parent=root)
            root.destroy()
            return 5
        def wake():
            if not ui.closing:
                if instance.wake():
                    ui.show()
                root.after(400,wake)
        # Keep a small, non-sensitive readiness indicator for the local installation check.
        def ready():
            if not ui.closing and ui.last_zone is not None and ui.tray and ui.tray.visible:
                try:
                    save_json(folder/'ready.json',dict(pid=os.getpid(),connected=True,apps=len(ui.guard.apps),
                                                      configured=bool(ui.guard.pin),armed=len(ui.guard.armed)))
                except OSError:
                    ui.warning='无法写入启动状态，请检查目录权限。'
            elif not ui.closing:
                root.after(600,ready)
        root.after(400,ready)
        root.after(400,wake)
        if '--tray' not in sys.argv or not ui.tray or not ui.guard.pin:
            ui.show()
        root.mainloop()
        return 0


if __name__=='__main__':
    raise SystemExit(main())
