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
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import window_guard as wg
from desktop_windows import DesktopWindows
from guard_history import History
from protection import Protection
from zone_status import ZoneWatcher, read_status

TITLE='Window Guard · ZoneDeck 联动版'
VERSION='1.0.0'
TEAL='#08685B'
INK='#132D38'
DIM='#48616D'
BG='#F1F5F6'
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
        center(root,790,564)
        root.minsize(700,495)
        font='Microsoft YaHei UI'
        style=ttk.Style(root)
        style.theme_use('clam')
        style.configure('.',font=(font,10),background=BG,foreground=INK)
        style.configure('TButton',padding=(12,7),background='white',bordercolor='#CFDCDE',borderwidth=1,
                        lightcolor='white',darkcolor='white',focuscolor=BG)
        style.map('TButton',background=[('active','#E0ECEA')])
        style.configure('Go.TButton',foreground='white',background=TEAL,bordercolor=TEAL,
                        lightcolor=TEAL,darkcolor=TEAL,focuscolor=TEAL)
        style.map('Go.TButton',background=[('active','#05463E')])
        style.configure('Treeview',font=(font,10),rowheight=int(32*root.winfo_fpixels('1i')/96),
                        background='white',fieldbackground='white',borderwidth=0)
        style.map('Treeview',background=[('selected','#CDEAE5')],foreground=[('selected',INK)])
        style.configure('Treeview.Heading',font=(font,9,'bold'),background='#E5EEEE',borderwidth=0,padding=(6,6))
        style.configure('TNotebook',borderwidth=0)
        style.configure('TNotebook.Tab',padding=(16,8),borderwidth=0,background=BG)
        style.map('TNotebook.Tab',background=[('selected','white')],foreground=[('selected',TEAL)])
        outer=ttk.Frame(root,padding=(23,18,23,14))
        outer.pack(fill='both',expand=True)
        head=ttk.Frame(outer)
        head.pack(fill='x')
        ttk.Label(head,text='Window Guard',font=('Segoe UI',19,'bold')).pack(side='left')
        ttk.Button(head,text='立即静默上锁',style='Go.TButton',command=self.manual_lock).pack(side='right')
        self.state=tk.StringVar()
        ttk.Label(outer,textvariable=self.state,foreground=TEAL,font=(font,10,'bold')).pack(anchor='w',pady=(5,11))
        self.book=ttk.Notebook(outer)
        self.book.pack(fill='both',expand=True)
        rules=ttk.Frame(self.book,padding=(12,12))
        events=ttk.Frame(self.book,padding=(12,12))
        self.book.add(rules,text='保护应用')
        self.book.add(events,text='触发记录')
        ttk.Label(rules,text='使用 ZoneDeck 隐藏后自动上锁。应用窗口重新显示时，需要分别输入 PIN。',foreground=DIM).pack(anchor='w',pady=(0,9))
        self.apps_list=self.table(rules,[('应用',225),('进程',135),('保护状态',230)])
        self.apps_list.bind('<Double-1>',lambda e:self.unlock_selected())
        row=ttk.Frame(rules)
        row.pack(fill='x',pady=(12,1))
        for label,fn in [('添加应用',self.add),('移除',self.remove),('设置或更改 PIN',self.set_pin)]:
            ttk.Button(row,text=label,command=fn).pack(side='left',padx=(0,6))
        ttk.Button(row,text='解锁所选应用',command=self.unlock_selected).pack(side='right')
        top=ttk.Frame(events)
        top.pack(fill='x',pady=(0,9))
        ttk.Label(top,text='近 30 天 · 最近 200 条，最新在前',foreground=DIM).pack(side='left')
        ttk.Button(top,text='打开日志目录',command=self.open_history).pack(side='right')
        self.history_list=self.table(events,[('本地时间',185),('应用',155),('事件',125),('结果',130)])
        self.book.bind('<<NotebookTabChanged>>',lambda e:self.refresh())
        self.status=tk.StringVar()
        ttk.Label(outer,textvariable=self.status,foreground=DIM,wraplength=680).pack(anchor='w',pady=(13,2))
        lower=ttk.Frame(outer)
        lower.pack(fill='x',pady=(6,0))
        ttk.Label(lower,text='窗口保护只用于防窥。文件和账户仍由 Windows 管理。',foreground=DIM,font=(font,9)).pack(side='left')
        ttk.Button(lower,text='退出',command=self.exit_checked).pack(side='right')
        ttk.Button(lower,text='收起到托盘',command=self.hide_main).pack(side='right',padx=7)

    @staticmethod
    def table(parent,cols):
        frame=ttk.Frame(parent)
        frame.pack(fill='both',expand=True)
        t=ttk.Treeview(frame,show='headings',height=5,selectmode='browse',columns=[a for a,_ in cols])
        for label,size in cols:
            t.heading(label,text=label,anchor='w')
            t.column(label,width=size,minwidth=78,anchor='w')
        sc=ttk.Scrollbar(frame,orient='vertical',command=t.yview)
        t.configure(yscrollcommand=sc.set)
        sc.pack(side='right',fill='y')
        t.pack(fill='both',expand=True)
        return t

    def refresh(self):
        if self.closing:
            return
        self._paint=False
        state='ZoneDeck 已连接' if self.last_zone else '等待 ZoneDeck 连接'
        self.state.set(f'{state}     ·     已锁定 {len(self.guard.armed)} / {len(self.guard.apps)}')
        for item in self.apps_list.get_children():
            if item not in self.guard.apps:
                self.apps_list.delete(item)
        for app in self.guard.apps:
            state=('需设置 PIN' if not self.guard.pin else '正在验证' if app in self.guard.pending else
                   '已上锁' if app in self.guard.armed else '下次隐藏时上锁')
            row=(app,'运行中' if app in self.windows.running else '未运行',state)
            if self.apps_list.exists(app):
                self.apps_list.item(app,values=row)
            else:
                self.apps_list.insert('','end',iid=app,values=row)
        if self._dirty_history and self.book.index('current')==1:
            self._dirty_history=False
            self.history_list.delete(*self.history_list.get_children())
            for r in self.history.recent():
                stamp=datetime.fromisoformat(r['time']).strftime('%Y-%m-%d %H:%M:%S')
                self.history_list.insert('','end',values=(stamp,r['app'],r['event'],r['result']))
        if not self.guard.pin:
            msg='还未设置 PIN，当前不会隐藏任何应用。请先设置 PIN。'
        elif self.last_zone is None:
            msg='ZoneDeck 尚未连接。已上锁的应用继续受保护，也可以点击「立即静默上锁」。'
        elif not self.guard.apps:
            msg='请先添加需要保护的应用。'
        else:
            msg='可以用 ZoneDeck 隐藏热键或双击鼠标中键。若应用没有自动弹出验证框，可在这里手动解锁。'
        self.status.set(self.warning or msg)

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
            frame=ttk.Frame(w,padding=(24,20))
            frame.pack(fill='both',expand=True)
            ttk.Label(frame,text='验证后打开应用',font=('Microsoft YaHei UI',15,'bold')).pack(anchor='w')
            ttk.Label(frame,text=target,foreground=TEAL,font=('Segoe UI',11,'bold')).pack(anchor='w',pady=(0,10))
            self.pin_entry=ttk.Entry(frame,show='●',font=('Segoe UI',13),justify='center')
            self.pin_entry.pack(fill='x',ipady=4)
            self.auth_text=tk.StringVar(value='请输入 Window Guard 的 PIN')
            ttk.Label(frame,textvariable=self.auth_text,foreground=DIM).pack(anchor='w',pady=(6,12))
            actions=ttk.Frame(frame)
            actions.pack(fill='x')
            self.confirm=ttk.Button(actions,text='解锁',style='Go.TButton',command=self.submit)
            self.confirm.pack(side='right')
            ttk.Button(actions,text='取消',command=self.dismiss).pack(side='right',padx=(0,8))
            w.bind('<Return>',lambda e:self.submit())
            w.bind('<Escape>',lambda e:self.dismiss())
            center(w,405,255)
            self.pin_entry.focus_set()
        if self.prompt is not None:
            seconds=ceil(self.guard.until-monotonic())
            if seconds>0:
                self.auth_text.set(f'尝试次数过多，请在 {seconds} 秒后重试。')
                self.confirm.state(['disabled'])
            elif self.confirm.instate(['disabled']):
                self.confirm.state(['!disabled'])
                self.auth_text.set('可以重新输入 PIN。')

    def submit(self):
        if not self.current or self.guard.until>monotonic():
            return
        code=self.pin_entry.get()
        self.pin_entry.delete(0,'end')
        result=self.guard.verify(self.current,code)
        if result!='成功':
            self.auth_text.set('PIN 不正确，应用仍处于锁定状态。')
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
            secret=simpledialog.askstring(TITLE,'请输入当前 Window Guard PIN',parent=self.root,show='●')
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
        first=simpledialog.askstring(TITLE,'设置 4 至 12 位数字 PIN',parent=self.root,show='●')
        if first is None:
            return
        if not first.isascii() or not first.isdigit() or not 4<=len(first)<=12:
            messagebox.showwarning(TITLE,'PIN 必须为 4 至 12 位数字。',parent=self.root)
            return
        confirm=simpledialog.askstring(TITLE,'再次输入新 PIN',parent=self.root,show='●')
        if confirm!=first:
            messagebox.showwarning(TITLE,'两次输入不一致，未保存。',parent=self.root)
            return
        pin=wg.make_pin(first)
        if self.save_cfg(pin=pin):
            self.guard.pin=pin
            self.status.set('已更新本地联动版 PIN。')
            if self.last_zone and self.last_zone['hidden']:
                self.manual_lock()

    def add(self):
        if not self.authorize():
            return
        wg.WindowGuard.add_running(self)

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
