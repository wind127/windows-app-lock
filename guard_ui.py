"""Presentation only. All sizing is in logical pixels at the window's current DPI."""
from __future__ import annotations

from datetime import datetime
import tkinter as tk
from tkinter import font as tkfont, ttk

from PIL import Image, ImageDraw, ImageTk

INK = '#182A34'
DIM = '#506371'
MUTED = '#60717E'
BG = '#F4F7F9'
PAPER = '#FFFFFF'
LINE = '#DCE4E9'
ACCENT = '#006C60'
GREEN = '#086853'
SOFT = '#DDF5EE'
BLUE = '#2459A5'
RED = '#AD302B'
AMBER = '#895005'
UI = 'Microsoft YaHei UI'

# Single-stroke icons, drawn on a 24-unit grid. No font or network dependency.
PATHS = {
    'shield': [[(12,2),(21,5),(21,11),(20,15),(17,19),(12,22),(7,19),(4,15),(3,11),(3,5),(12,2)],
               [(8,11),(11,14),(16,9)]],
    'plus': [[(5,12),(19,12)],[(12,5),(12,19)]],
    'tray': [[(3,13),(3,20),(21,20),(21,13)],[(12,3),(12,15)],[(7,10),(12,15),(17,10)]],
    'remove': [[(3,6),(21,6)],[(6,6),(7,21),(17,21),(18,6)],[(9,6),(9,3),(15,3),(15,6)],
               [(10,10),(10,17)],[(14,10),(14,17)]],
    'folder': [[(2,6),(2,19),(22,19),(22,7),(12,7),(10,4),(2,4),(2,8)],[(2,10),(22,10)]],
    'clock': [[(12,6),(12,12),(16,14)]],
    'window': [[(3,4),(21,4),(21,20),(3,20),(3,4)],[(3,9),(21,9)],[(9,9),(9,20)]],
    'key': [[(10,14),(19,5),(22,8),(20,10),(18,8)],[(16,8),(19,11)]],
    'info': [[(12,11),(12,16)]],
}


class Theme:
    dim = DIM

    def __init__(self, root):
        self.root = root
        self.scale = max(1.0, root.winfo_fpixels('1i') / 96)
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self._images = {}
        self._fonts = {}
        self._elements = set()
        self.configure()

    def px(self, size):
        return round(size * self.scale)

    def font(self, size=14, bold=False, family=UI):
        key = (size, bold, family)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(root=self.root, family=family,
                size=-self.px(size), weight='bold' if bold else 'normal')
        return self._fonts[key]

    def image(self, key, size, paint, background=None):
        if key not in self._images:
            im = (Image.new('RGB', (size*4, size*4), background) if background
                  else Image.new('RGBA', (size*4, size*4)))
            paint(ImageDraw.Draw(im), size*4)
            self._images[key] = ImageTk.PhotoImage(
                im.resize((size, size), Image.Resampling.LANCZOS), master=self.root)
        return self._images[key]

    def icon(self, name, color=INK, size=16, tile=None):
        def draw(d, span):
            inset = span*.17 if tile else 0
            k = (span-inset*2)/24
            value = lambda v: round(inset + k*v)
            stroke = max(3, round(k*1.9))
            if tile:
                d.rounded_rectangle((0,0,span-1,span-1), radius=span*.28, fill=tile)
            def box(*coords):
                return tuple(map(value, coords))
            if name in ('lock','unlock'):
                d.rounded_rectangle(box(4,10,20,21),radius=k*2,outline=color,width=stroke)
                d.arc(box(7,2,17,14), 180, 360, fill=color, width=stroke)
                for x in ([8] if name == 'unlock' else [8,16]):
                    d.line(box(x,7,x,10), fill=color, width=stroke)
                d.line(box(12,14,12,17), fill=color, width=stroke)
            if name in ('clock','info'):
                d.ellipse(box(2,2,22,22), outline=color, width=stroke)
            if name=='info':
                d.ellipse(box(10.8,6.5,13.2,8.9),fill=color)
            if name=='key':
                d.ellipse(box(2,12,12,22), outline=color,width=stroke)
            if name=='dot':
                d.ellipse(box(4,4,20,20),fill=color)
            for points in PATHS.get(name, []):
                d.line([(value(x),value(y)) for x,y in points],fill=color,width=stroke,joint='curve')
        return self.image(('icon',name,color,size,tile), self.px(size), draw)

    def patch(self, fill, edge=None, radius=7, weight=1, underline=False, background=PAPER):
        # Tk expands the centre of the image without stretching its corners.
        def draw(d, span):
            if fill is None:
                return
            if underline:
                h = self.px(3)*4
                d.rounded_rectangle((0,span-h,span-1,span-1),h//2,fill=fill)
            else:
                d.rounded_rectangle((0,0,span-1,span-1), radius=self.px(radius)*4,
                    fill=fill,outline=edge,width=self.px(weight)*4)
        # Tk tiles each nine-slice centre. A roomy opaque tile avoids thousands
        # of Windows alpha blends during a resize or a PIN field repaint.
        return self.image(('patch',fill,edge,radius,weight,underline,background),
                          2*self.px(radius+2)+96,draw,background)

    def surface(self, name, normal, states=(), radius=7):
        element = 'WG.' + name
        if element not in self._elements:
            if element not in self.style.element_names():
                self.style.element_create(element,'image',normal,*states,
                                          border=self.px(radius+1),sticky='nsew',
                                          width=1,height=1,padding=0)
            self._elements.add(element)
        return element

    def configure(self):
        p, st = self.px, self.style
        st.configure('.', background=BG, foreground=INK, font=self.font(), borderwidth=0)
        st.configure('Paper.TFrame',background=PAPER)
        panel=self.surface('panel',self.patch(PAPER,LINE,11,background=BG),radius=11)
        st.layout('Panel.TFrame',[(panel,dict(sticky='nsew'))])
        st.configure('Panel.TFrame',background=BG)
        types = {
            'Primary':(ACCENT,ACCENT,'#00584F','#074C44',PAPER),
            'Main':(ACCENT,ACCENT,'#00584F','#074C44',PAPER),
            'Normal':(PAPER,'#CDD8DE','#F1F7F8','#E5EFF1',INK),
            'Quiet':(BG,BG,'#E5ECEF','#DDE7EB',DIM),
            'Accent':('#E1F4F0','#E1F4F0','#D0EDE7','#BFE8E0',ACCENT),
            'Remove':(PAPER,LINE,'#FDEDEB','#F9DBD8',RED),
        }
        for name,(base,edge,over,down,fg) in types.items():
            style=name+'.TButton'
            surrounding=BG if name in ('Quiet','Main') else PAPER
            field=self.surface(name,self.patch(base,edge,background=surrounding),[
                ('disabled',self.patch('#EDF1F4','#DCE4E9',background=surrounding)),
                ('pressed',self.patch(down,edge,background=surrounding)),
                ('focus',self.patch(base,'#2476C0',weight=2,background=surrounding)),
                ('active',self.patch(over,edge,background=surrounding))])
            st.layout(style,[(field,dict(sticky='nsew',children=[
                ('Button.padding',dict(sticky='nsew',children=[
                    ('Button.label',dict(sticky='nsew'))]))]))])
            st.configure(style,foreground=fg,background=base,anchor='center',width=0,
                         padding=(p(13),p(8)),font=self.font(13,name in ('Primary','Main')))
            st.map(style,foreground=[('disabled','#697B86')])
        st.configure('TNotebook',background=BG,borderwidth=0,tabmargins=(0,0,0,p(13)))
        client=self.surface('book',self.patch(BG,background=BG))
        st.layout('TNotebook',[(client,dict(sticky='nsew'))])
        strip=self.surface('strip',self.patch(None,background=BG),[
            ('selected',self.patch(ACCENT,underline=True,background=BG)),
            ('active',self.patch('#D6E4E7',underline=True,background=BG))])
        st.layout('TNotebook.Tab',[(strip,dict(sticky='nsew',children=[
            ('Notebook.padding',dict(sticky='nsew',children=[
                ('Notebook.focus',dict(sticky='nsew',children=[
                    ('Notebook.label',dict(sticky='nsew'))]))]))]))])
        st.configure('TNotebook.Tab',background=BG,foreground=DIM,padding=(p(14),p(9),p(14),p(12)),
                     font=self.font(14,True),focuscolor=ACCENT)
        st.map('TNotebook.Tab',foreground=[('selected',ACCENT),('active',INK)],padding=[],expand=[])
        st.configure('Treeview',font=self.font(14),background=PAPER,fieldbackground=PAPER,
                     foreground=INK,rowheight=p(48),borderwidth=0,relief='flat',indent=0)
        st.layout('Treeview',[('Treeview.treearea',dict(sticky='nsew'))])
        st.configure('Treeview.Heading',background='#F2F6F8',foreground=DIM,
                     font=self.font(12,True),borderwidth=0,padding=(p(12),p(8)),relief='flat')
        st.map('Treeview.Heading',background=[('active','#F2F6F8')])
        st.layout('Treeview.Heading',[('Treeheading.cell',dict(sticky='nsew',children=[
            ('Treeheading.padding',dict(sticky='nsew',children=[
                ('Treeheading.text',dict(sticky='w'))]))]))])
        st.map('Treeview',background=[('selected','#DDF3EF')],foreground=[('selected','#094840')])
        st.configure('Log.Treeview',rowheight=p(33),font=self.font(13))
        st.configure('Vertical.TScrollbar',troughcolor=PAPER,background='#C5D3D8',
                     arrowcolor=DIM,arrowsize=p(12),borderwidth=0,gripcount=0)
        entry=self.surface('entry',self.patch(PAPER,'#BCCBD2'),[
            ('focus',self.patch(PAPER,ACCENT,weight=2))])
        st.layout('Guard.TEntry',[(entry,dict(sticky='nsew',children=[
            ('Entry.padding',dict(sticky='nsew',children=[
                ('Entry.textarea',dict(sticky='nsew'))]))]))])
        st.configure('Guard.TEntry',padding=(p(11),p(9)),foreground=INK,fieldbackground=PAPER,
                     insertcolor=ACCENT,selectbackground=ACCENT,selectforeground=PAPER)

    def button(self, parent, text, action, kind='Normal', icon=None):
        btn=ttk.Button(parent,text=text,command=action,style=kind+'.TButton',cursor='hand2')
        if icon:
            color={'Main':PAPER,'Primary':PAPER,'Accent':ACCENT,'Remove':RED,'Quiet':DIM}.get(kind,INK)
            btn.configure(image=(self.icon(icon,color,16),'disabled',self.icon(icon,'#74838D',16)),compound='left')
        btn.bind('<Return>',lambda e: (btn.invoke(),'break')[1])
        return btn

    def label(self,parent,text='',size=14,color=INK,bold=False,bg=BG,**kw):
        return tk.Label(parent,text=text,bg=bg,fg=color,bd=0,padx=0,pady=0,
                        font=self.font(size,bold),anchor=kw.pop('anchor','w'),**kw)

    def badge_style(self,result):
        if result in ('成功','已上锁','已静默上锁','已重新上锁'):
            group,fg,bg='Good',GREEN,SOFT
        elif result in ('失败','遮挡失败','监控异常','过于频繁','未设置密码','需设置 PIN'):
            group,fg,bg='Error',RED,'#FDE9E7'
        elif result in ('正在验证','待验证'):
            group,fg,bg='Pending',AMBER,'#FFF0D7'
        elif result in ('下次隐藏时上锁','等待上锁'):
            group,fg,bg='Waiting',BLUE,'#E8F1FE'
        else:
            group,fg,bg='Other',DIM,'#EBF0F3'
        style=group+'.TLabel'
        if 'WG.'+group not in self._elements:
            tile=self.surface(group,self.patch(bg,radius=6),radius=6)
            self.style.layout(style,[(tile,dict(sticky='nsew',children=[
                ('Label.padding',dict(sticky='nsew',children=[
                    ('Label.label',dict(sticky='nsew'))]))]))])
            self.style.configure(style,background=PAPER,foreground=fg,
                font=self.font(12,True),padding=(self.px(9),self.px(4)))
        return style

class StatusTable(ttk.Treeview):
    """Keep native selection and keyboard navigation. Reuse visible status labels on scroll."""
    def __init__(self, parent, theme, history=False, activate=None):
        p = theme.px
        host = ttk.Frame(parent, style='Paper.TFrame')
        host.pack(fill='both',expand=True)
        cols = (('本地时间',180),('应用',168),('事件',142),('结果',136)) if history else (
                ('应用名称',254),('运行状态',156),('保护状态',188))
        super().__init__(host,show='headings' if history else ('tree','headings'),
                         height=3,selectmode='browse',takefocus=True,
                         columns=[k for k,_ in (cols if history else cols[1:])],
                         style='Log.Treeview' if history else 'Treeview')
        self.theme = theme
        self.history = history
        self.activate = activate
        self.badges = []
        self.results = {}
        self.row_height=p(33 if history else 48)
        self._scheduled = None
        for i,(title,width) in enumerate(cols):
            index = '#0' if i==0 and not history else title
            self.heading(index,text=title,anchor='w')
            self.column(index,width=p(width),minwidth=p(124 if i==len(cols)-1 else 80),anchor='w')
        self.tag_configure('alternate',background='#F9FBFC')
        self.bar=ttk.Scrollbar(host,orient='vertical',command=self.yview)
        self.configure(yscrollcommand=self._scroll)
        self.bar.pack(side='right',fill='y')
        self.pack(fill='both',expand=True)
        self.empty=theme.label(self,size=14,color=DIM,bg=PAPER,justify='center',anchor='center')
        self.empty.configure(image=theme.icon('clock' if history else 'window',MUTED,36,'#EAF0F4'),
                             compound='top',pady=p(6))
        self.bind('<Configure>',self.schedule)
        self.bind('<Map>',self.schedule)
        self.bind('<ButtonRelease-1>',self.schedule)
        self.bind('<B1-Motion>',self.schedule)
        self.bind('<<TreeviewSelect>>',self.schedule)
        if activate:
            self.bind('<Double-1>',self._open)
            self.bind('<Return>',lambda event: activate())
        self.bind('<Destroy>',self._destroy)

    def _destroy(self,event):
        if self._scheduled:
            self.after_cancel(self._scheduled)
            self._scheduled=None

    def _open(self,event):
        if self.identify_row(event.y):
            self.activate()

    def _scroll(self,first,last):
        self.bar.set(first,last)
        if float(first)<=0 and float(last)>=1:
            if self.bar.winfo_manager():
                self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(side='right',fill='y',before=self)
        self.schedule()

    def schedule(self,event=None):
        if self._scheduled is None:
            self._scheduled=self.after(16,self._paint)

    def _select_badge(self,event):
        key=event.widget.row_id
        if self.exists(key):
            self.focus_set()
            self.focus(key)
            self.selection_set(key)

    def _wheel(self,event):
        self.yview_scroll(-1 if event.delta>0 else 1,'units')
        return 'break'

    def _paint(self):
        self._scheduled=None
        keys=self.get_children()
        if not keys:
            text='暂无触发记录' if self.history else '还没有受保护的应用'
            self.empty.configure(text=text)
            self.empty.place(relx=.5,rely=.59,anchor='center')
        else:
            self.empty.place_forget()
        start=max(0,round(self.yview()[0]*len(keys))-1)
        stop=start+self.winfo_height()//self.row_height+3
        used=0
        col='结果' if self.history else '保护状态'
        for iid in keys[start:stop]:
            rect=self.bbox(iid,col)
            if not rect or iid not in self.results:
                continue
            x,y,width,height=rect
            if y+height//2>=self.winfo_height():
                continue
            if used>=len(self.badges):
                badge=ttk.Label(self,takefocus=False)
                badge.bind('<Button-1>',self._select_badge)
                badge.bind('<MouseWheel>',self._wheel)
                if self.activate:
                    badge.bind('<Double-1>',lambda event:self.activate())
                self.badges.append(badge)
            badge=self.badges[used]
            used+=1
            value=self.results[iid]
            badge.row_id=iid
            badge.configure(text=value,style=self.theme.badge_style(value))
            badge.place(x=x+self.theme.px(9),y=y+height//2,anchor='w')
        for badge in self.badges[used:]:
            badge.place_forget()

    def show_apps(self,guard,running):
        for key in self.get_children():
            if key not in guard.apps:
                self.delete(key)
                self.results.pop(key,None)
        for i,name in enumerate(guard.apps):
            self.results[name]=('需设置 PIN' if not guard.pin else '正在验证' if name in guard.pending else
                                '已上锁' if name in guard.armed else '下次隐藏时上锁')
            active=name in running
            icon=self.theme.icon('window',ACCENT if active else MUTED,29, '#E0F4EF' if active else '#E9EEF2')
            row=dict(text='  '+name,image=icon,values=('   运行中' if active else '   未运行',''),
                     tags=('alternate',) if i%2 else ())
            if self.exists(name):
                self.item(name,**row)
            else:
                self.insert('','end',iid=name,**row)
        self.schedule()

    def show_events(self,rows):
        offset=self.yview()[0]
        self.delete(*self.get_children())
        self.results.clear()
        for i,r in enumerate(rows):
            stamp=datetime.fromisoformat(r['time']).strftime('%Y-%m-%d  %H:%M:%S')
            key=self.insert('','end',values=('   '+stamp,'   '+r['app'],'   '+r['event'],''),
                            tags=('alternate',) if i%2 else ())
            self.results[key]=r['result']
        self.yview_moveto(offset)
        self.schedule()
