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

from guard_ui import Theme, StatusTable, ACCENT, BG, PAPER, DIM, INK, GREEN, RED, AMBER, SOFT

TITLE='Window Guard · ZoneDeck 联动版'
VERSION='1.1.0'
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
        root=self.root
        root.title(TITLE)
        wg.apply_window_icon(root)
        root.configure(bg=BG)
        self.view=v=Theme(root)
        p=v.px
        center(root,760,506)
        root.minsize(min(p(638),root.winfo_screenwidth()-32),min(p(444),root.winfo_screenheight()-80))

        main=ttk.Frame(root,padding=(p(24),p(21),p(24),p(14)))
        main.pack(fill='both',expand=True)
        header=ttk.Frame(main)
        header.pack(fill='x',pady=(0,p(15)))
        v.label(header,image=v.icon('shield',PAPER,48,ACCENT)).pack(side='left',padx=(0,p(13)))
        self.lock_button=v.button(header,'立即静默上锁',self.manual_lock,'Main','lock')
        self.lock_button.pack(side='right')
        title=ttk.Frame(header)
        title.pack(side='left',fill='y')
        v.label(title,'Window Guard',22,INK,True).pack(anchor='w')
        meta=ttk.Frame(title)
        meta.pack(anchor='w',pady=(p(3),0))
        self.connection=v.label(meta,size=12,bold=True,compound='left')
        self.connection.pack(side='left')
        self.state=tk.StringVar()
        v.label(meta,size=12,color=DIM,textvariable=self.state).pack(side='left',padx=p(11))

        self.book=ttk.Notebook(main)
        self.book.pack(fill='both',expand=True)
        rules=ttk.Frame(self.book,style='Panel.TFrame',padding=(p(16),p(12)))
        events=ttk.Frame(self.book,style='Panel.TFrame',padding=(p(16),p(12)))
        self.book.add(rules,text=' 保护应用',image=v.icon('window',DIM,17),compound='left')
        self.book.add(events,text=' 触发记录',image=v.icon('clock',DIM,17),compound='left')

        rules_top=ttk.Frame(rules,style='Paper.TFrame')
        rules_top.pack(fill='x',pady=(0,p(11)))
        self.add_button=v.button(rules_top,'添加应用',self.add,'Accent','plus')
        self.add_button.pack(side='right')
        self.instructions=v.label(rules_top,'隐藏工作区时自动上锁，重新打开应用时验证 PIN。',13,DIM,bg=PAPER)
        self.instructions.pack(side='left')
        actions=ttk.Frame(rules,style='Paper.TFrame')
        actions.pack(side='bottom',fill='x',pady=(p(10),0))
        self.apps_list=StatusTable(rules,v,activate=self.unlock_selected)
        self.apps_list.bind('<<TreeviewSelect>>',self.refresh_buttons,add='+')
        self.pin_button=v.button(actions,'设置 PIN',self.set_pin,'Normal','key')
        self.pin_button.pack(side='left')
        self.unlock_button=v.button(actions,'解锁所选应用',self.unlock_selected,'Normal','unlock')
        self.unlock_button.pack(side='right')
        self.remove_button=v.button(actions,'移除',self.remove,'Remove','remove')
        self.remove_button.pack(side='right',padx=(0,p(9)))

        events_top=ttk.Frame(events,style='Paper.TFrame')
        events_top.pack(fill='x',pady=(0,p(11)))
        v.label(events_top,'近 30 天内的最新 200 条记录',13,DIM,bg=PAPER).pack(side='left')
        self.history_button=v.button(events_top,'打开日志目录',self.open_history,'Normal','folder')
        self.history_button.pack(side='right')
        self.history_list=StatusTable(events,v,history=True)
        self.book.bind('<<NotebookTabChanged>>',lambda e:self.refresh())

        bottom=ttk.Frame(main)
        bottom.pack(fill='x',pady=(p(12),0))
        v.button(bottom,'退出',self.exit_checked,'Quiet').pack(side='right')
        v.button(bottom,'收起到托盘',self.hide_main,'Quiet','tray').pack(side='right',padx=(0,p(6)))
        self.status=tk.StringVar()
        self.status_label=v.label(bottom,size=12,color=DIM,textvariable=self.status,justify='left',
                                  image=v.icon('info',DIM,16),compound='left',wraplength=p(387))
        self.status_label.pack(side='left',fill='x',expand=True)
        def fit_status(event):
            wrap=max(p(120),event.width-p(26))
            if int(self.status_label.cget('wraplength'))!=wrap:
                self.status_label.configure(wraplength=wrap)
        self.status_label.bind('<Configure>',fit_status)

    @staticmethod
    def _enable(button,enabled):
        button.state(['!disabled'] if enabled else ['disabled'])
        button.configure(cursor='hand2' if enabled else 'arrow')

    def refresh_buttons(self,event=None):
        selected=self.apps_list.selection()
        name=selected[0] if selected else None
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
        self.apps_list.show_apps(self.guard,self.windows.running)
        self.refresh_buttons()
        if self._dirty_history and self.book.index('current')==1:
            self._dirty_history=False
            self.history_list.show_events(self.history.recent())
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
            frame=ttk.Frame(w,style='Paper.TFrame',padding=(p(26),p(24),p(26),p(22)))
            frame.pack(fill='both',expand=True)
            title=ttk.Frame(frame,style='Paper.TFrame')
            title.pack(fill='x',pady=(0,p(19)))
            v.label(title,image=v.icon('lock',ACCENT,46,SOFT),bg=PAPER).pack(side='left',padx=(0,p(13)))
            caption=ttk.Frame(title,style='Paper.TFrame')
            caption.pack(side='left',fill='x',expand=True)
            v.label(caption,'解锁应用',19,INK,True,bg=PAPER).pack(anchor='w')
            v.label(caption,target,14,ACCENT,True,bg=PAPER,wraplength=p(278),
                    justify='left').pack(anchor='w',pady=(p(3),0))
            v.label(frame,'Window Guard PIN',13,INK,True,bg=PAPER).pack(anchor='w',pady=(0,p(6)))
            self.pin_entry=ttk.Entry(frame,style='Guard.TEntry',show='●',font=v.font(17),justify='center')
            self.pin_entry.pack(fill='x')
            self.auth_text=tk.StringVar(value='验证成功后只解锁此应用。')
            self.auth_label=v.label(frame,textvariable=self.auth_text,size=13,color=DIM,bg=PAPER,
                                    wraplength=p(342),justify='left')
            self.auth_label.pack(fill='x',pady=(p(7),p(20)))
            actions=ttk.Frame(frame,style='Paper.TFrame')
            actions.pack(fill='x')
            self.cancel_button=v.button(actions,'取消',self.dismiss)
            self.cancel_button.pack(side='left',expand=True,fill='x',padx=(0,p(6)))
            self.confirm=v.button(actions,'解锁',self.submit,'Primary')
            self.confirm.pack(side='right',expand=True,fill='x',padx=(p(6),0))
            w.bind('<Return>',lambda e:self.submit())
            w.bind('<Escape>',lambda e:self.dismiss())
            w.update_idletasks()
            center(w,404,max(250,ceil(frame.winfo_reqheight()/v.scale)))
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
        v=self.view
        p=v.px
        w=wg.new_window(self.root)
        w.title('添加应用 · Window Guard')
        w.transient(self.root)
        w.configure(bg=BG)
        center(w,730,469)
        w.minsize(p(520),p(350))
        body=ttk.Frame(w,padding=p(20))
        body.pack(fill='both',expand=True)
        v.label(body,'选择正在运行的应用',18,INK,True).pack(anchor='w')
        v.label(body,'会保护这个程序的所有窗口。请选择应用本身，避免误选启动器。',13,DIM).pack(
            anchor='w',pady=(p(5),p(13)))
        footer=ttk.Frame(body)
        footer.pack(side='bottom',fill='x',pady=(p(13),0))
        panel=ttk.Frame(body,style='Panel.TFrame',padding=p(10))
        panel.pack(fill='both',expand=True)
        table=ttk.Treeview(panel,columns=('name','title'),show='headings',height=4,
                           style='Log.Treeview',selectmode='browse')
        for col,label,width in [('name','程序名称',210),('title','窗口标题',385)]:
            table.heading(col,text=label,anchor='w')
            table.column(col,width=p(width),minwidth=p(100),anchor='w')
        scroll=ttk.Scrollbar(panel,orient='vertical',command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        table.pack(fill='both',expand=True)
        path_label=v.label(body,'',12,DIM,wraplength=p(465),justify='left')
        path_label.pack(side='bottom',anchor='w',pady=(p(9),0))
        rows={}
        def choose(event=None):
            if event and event.type==tk.EventType.ButtonPress and not table.identify_row(event.y):
                return
            selection=table.selection()
            if selection and selection[0] in rows:
                row=rows[selection[0]]
                w.destroy()
                self.add_app(row['name'],row['path'])
        def selected(event=None):
            selection=table.selection()
            row=rows.get(selection[0]) if selection else None
            self._enable(accept,bool(row))
            path_label.configure(text=row['path'] if row else
                ('选中应用可查看程序路径。' if rows else '没有可添加的窗口。打开应用后点「刷新」。'))
        def fill():
            table.delete(*table.get_children())
            rows.clear()
            skip=DENY|{name.casefold() for name in self.guard.apps}|{Path(sys.executable).name.casefold()}
            for row in wg.visible_apps():
                if not row['path'] or row['name'].casefold() in skip:
                    continue
                key=table.insert('','end',values=('   '+row['name'],'   '+row['title']))
                rows[key]=row
            selected()
        v.button(footer,'刷新',fill).pack(side='left')
        accept=v.button(footer,'添加应用',choose,'Main','plus')
        accept.pack(side='right')
        v.button(footer,'取消',w.destroy).pack(side='right',padx=(0,p(9)))
        table.bind('<<TreeviewSelect>>',selected)
        table.bind('<Double-1>',choose)
        table.bind('<Return>',choose)
        w.bind('<Escape>',lambda e:w.destroy())
        fill()
        table.focus_set()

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
        if not wg.pystray or not wg.tray_image() or not wg.resource_path('assets/window_guard.ico').is_file():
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
