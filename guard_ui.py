"""Presentation only. All sizing is in logical pixels at the window's current DPI."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont, ttk
from weakref import WeakKeyDictionary

from PIL import Image, ImageDraw, ImageTk

from guard_i18n import I18n, NO_PIN_STATUS

# Neutral surfaces, text, brand and feedback colors shared by all windows.
INK, DIM, MUTED = '#182529', '#4D6067', '#63757D'
BG, PAPER, LINE = '#F7F9FA', '#FFFFFF', '#DEE5E8'
RAIL, SELECTED = '#EFF3F5', '#D5EDE9'
ACCENT, GREEN, SOFT = '#006D62', '#075F51', '#E2F5F0'
BLUE, RED, AMBER = '#235AA0', '#AC2926', '#855009'
UI = 'Microsoft YaHei UI'
ICONS = Path(__file__).resolve().parent / 'assets' / 'fluent'
GLYPHS = ('shield lock unlock key remove plus tray folder clock window info check '
          'error apps dismiss search power mail notes browser').split()
FALLBACKS = (
    (('browser', 'edge', 'chrome', 'firefox'), 'browser', '#205AAD', '#E5F0FF'),
    (('mail', 'outlook'), 'mail', '#6B4AA9', '#F0EAFE'),
    (('notes', 'notepad', 'writer'), 'notes', '#94600A', '#FFF2CF'),
)


def icons_ready():
    """Check the bundled resources without initializing Tk or touching the profile."""
    try:
        for name in GLYPHS:
            with Image.open(ICONS / (name + '.png')) as im:
                if im.size != (96, 96) or 'A' not in im.getbands():
                    return False
                im.verify()
    except (OSError, SyntaxError, ValueError):
        return False
    return True


class Theme:
    dim = DIM

    def __init__(self, root, tr=None):
        self.root = root
        self.tr = tr if tr is not None else I18n()
        self._captions = WeakKeyDictionary()
        self._listeners = set()
        self.scale = max(1.0, root.winfo_fpixels('1i') / 96)
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self._images = {}
        self._apps = {}
        self._fonts = {}
        self._elements = set()
        self.configure()

    def on_language_change(self, widget, callback):
        """Keep the callback only while its window or table is alive."""
        def detach(event):
            if event.widget is widget:
                self._listeners.discard(callback)
        widget.bind('<Destroy>', detach, add='+')
        self._listeners.add(callback)

    def retranslate(self):
        # Keep the original captions so switching back never needs a reverse
        # lookup. Fields backed by StringVars belong to their controllers.
        for widget, source in self._captions.items():
            if widget.winfo_exists():
                widget.configure(text=self.tr(source))
        for callback in tuple(self._listeners):
            callback()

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

    def icon(self, name, color=INK, size=16, tile=None, gap=0):
        key = ('icon', name, color, size, tile, gap)
        if key in self._images:
            return self._images[key]
        span = self.px(size)
        if name == 'dot':
            return self.image(key, span, lambda d, w: d.ellipse(
                (w*.16, w*.16, w*.84, w*.84), fill=color))
        canvas = Image.new('RGBA', (span + self.px(gap), span))
        glyph = span
        if tile:
            layer = Image.new('RGBA', (span*4, span*4))
            ImageDraw.Draw(layer).rounded_rectangle((0, 0, span*4-1, span*4-1),
                                                     radius=span, fill=tile)
            canvas.paste(layer.resize((span, span), Image.Resampling.LANCZOS))
            glyph = round(span * .65)
        offset = (span - glyph) // 2
        with Image.open(ICONS / (name + '.png')) as source:
            alpha = source.getchannel('A').resize((glyph, glyph), Image.Resampling.LANCZOS)
        canvas.paste(color, (offset, offset, offset+glyph, offset+glyph), alpha)
        self._images[key] = ImageTk.PhotoImage(canvas, master=self.root)
        return self._images[key]

    def set_app_icon(self, name, image):
        self._apps[name] = {
            size: ImageTk.PhotoImage(image.resize((self.px(size),)*2, Image.Resampling.LANCZOS),
                                     master=self.root)
            for size in (32, 48)
        }

    def forget_app(self, name):
        self._apps.pop(name, None)

    def app_icon(self, name, size=32):
        if name in self._apps:
            return self._apps[name][size]
        for terms, icon, color, bg in FALLBACKS:
            if any(term in name.casefold() for term in terms):
                return self.icon(icon, color, size, bg)
        return self.icon('window', ACCENT, size, SOFT)

    def patch(self, fill, edge=None, radius=6, weight=1, background=PAPER):
        def draw(d, span):
            d.rounded_rectangle((0, 0, span-1, span-1), radius=self.px(radius)*4,
                                fill=fill, outline=edge, width=self.px(weight)*4)
        # A roomy opaque centre avoids thousands of Windows alpha blends
        # when Tk tiles a large nine-slice element.
        return self.image(('patch', fill, edge, radius, weight, background),
                          2*self.px(radius+2)+96, draw, background)

    def surface(self, name, normal, states=(), radius=7):
        element = 'WG.' + name
        if element not in self._elements:
            if element not in self.style.element_names():
                self.style.element_create(element,'image',normal,*states,
                                          border=self.px(radius+1),sticky='nsew',
                                          width=self.px(9) if name in ('trough','thumb') else 1,
                                          height=self.px(24) if name=='thumb' else 1,padding=0)
            self._elements.add(element)
        return element

    def configure(self):
        p, st = self.px, self.style
        st.configure('.', background=BG, foreground=INK, font=self.font(), borderwidth=0)
        st.configure('Paper.TFrame',background=PAPER)
        panel=self.surface('panel',self.patch(PAPER,LINE,11,background=BG),radius=11)
        st.layout('Panel.TFrame',[(panel,dict(sticky='nsew'))])
        st.configure('Panel.TFrame',background=BG)
        st.configure('Rail.TFrame', background=RAIL)
        st.configure('Mint.TFrame', background=SOFT)
        banner = self.surface('banner', self.patch(SOFT, radius=10, background=BG), radius=10)
        st.layout('Banner.TFrame', [(banner, dict(sticky='nsew'))])
        st.configure('Banner.TFrame', background=BG)
        # Fill, border, hover, pressed, text, surrounding surface.
        types = {
            'Primary': (ACCENT, ACCENT, '#00584F', '#074C44', PAPER, PAPER),
            'Main': (ACCENT, ACCENT, '#00584F', '#074C44', PAPER, BG),
            'Lock': (ACCENT, ACCENT, '#00584F', '#074C44', PAPER, SOFT),
            'Normal': (PAPER, '#CED8DC', '#F5F8F9', '#ECF2F4', INK, PAPER),
            'Outline': (PAPER, '#C9D5D9', '#F1F7F8', '#E5EFF1', INK, BG),
            'Rail': (RAIL, RAIL, '#E2E9EC', '#DCE6E9', INK, RAIL),
            'Current': (SELECTED, SELECTED, '#CBE9E5', '#C0E2DC', GREEN, RAIL),
            'Filter': (PAPER, PAPER, '#F2F5F6', '#E9EEF1', DIM, PAPER),
            'Selected': (SOFT, SOFT, '#D9F0EB', '#CDEBE5', GREEN, PAPER),
            'Remove': (PAPER, LINE, '#FDEDEB', '#F9DBD8', RED, PAPER),
        }
        self.button_colors = {}
        for name, (base, edge, over, down, fg, surrounding) in types.items():
            self.button_colors[name] = fg
            style = name + '.TButton'
            rail = name in ('Rail', 'Current')
            bold = name in ('Primary', 'Main', 'Lock', 'Current', 'Selected')
            field = self.surface(name, self.patch(base, edge, background=surrounding), [
                ('disabled', self.patch('#EDF1F3', '#DEE5E9', background=surrounding)),
                ('pressed', self.patch(down, edge, background=surrounding)),
                ('focus', self.patch(base, '#2270BB', weight=2, background=surrounding)),
                ('active', self.patch(over, edge, background=surrounding))], radius=6)
            st.layout(style, [(field, dict(sticky='nsew', children=[
                ('Button.padding', dict(sticky='nsew', children=[
                    ('Button.label', dict(sticky='nsew'))]))]))])
            # Keep the left icon alignment and allow for the English label
            # at fractional Windows display scales.
            pad = (p(14), p(10), p(7), p(10)) if rail else (p(12), p(8))
            st.configure(style, foreground=fg, background=base, width=0, padding=pad,
                         anchor='w' if rail else 'center', font=self.font(14 if rail else 13, bold))
            st.map(style, foreground=[('disabled', '#64727B')])
        # Keep native Ctrl+Tab handling. The visible navigation lives in the side rail.
        client = self.surface('book', self.patch(BG, background=BG), radius=6)
        st.layout('TNotebook', [(client, dict(sticky='nsew'))])
        st.configure('TNotebook', background=BG, borderwidth=0, tabmargins=0)
        st.layout('TNotebook.Tab', [('null', dict(sticky='nsew'))])
        st.configure('TNotebook.Tab', padding=0, borderwidth=0)
        st.configure('Treeview',font=self.font(14),background=PAPER,fieldbackground=PAPER,
                     foreground=INK,rowheight=p(52),borderwidth=0,relief='flat',indent=0)
        st.layout('Treeview',[('Treeview.treearea',dict(sticky='nsew'))])
        st.configure('Treeview.Heading',background='#F5F7F8',foreground=DIM,
                     font=self.font(12,True),borderwidth=0,padding=(p(12),p(8)),relief='flat')
        st.map('Treeview.Heading',background=[('active','#F5F7F8')])
        st.layout('Treeview.Heading',[('Treeheading.cell',dict(sticky='nsew',children=[
            ('Treeheading.padding',dict(sticky='nsew',children=[
                ('Treeheading.text',dict(sticky='w'))]))]))])
        st.map('Treeview',background=[('selected','#DDF3EF')],foreground=[('selected','#094840')])
        st.configure('Log.Treeview',rowheight=p(38),font=self.font(13))
        trough = self.surface('trough', self.patch(PAPER, radius=0), radius=0)
        thumb = self.surface('thumb', self.patch('#B3C2C8', radius=3), [
            ('active', self.patch('#83979F', radius=3))], radius=3)
        st.layout('Vertical.TScrollbar', [(trough, dict(sticky='ns', children=[
            (thumb, dict(expand=True, sticky='nswe'))]))])
        st.configure('Vertical.TScrollbar', width=p(10), arrowsize=p(10))
        entry=self.surface('entry',self.patch(PAPER,'#BCCBD2',radius=7),[
            ('focus',self.patch(PAPER,ACCENT,radius=7,weight=2))])
        st.layout('Guard.TEntry',[(entry,dict(sticky='nsew',children=[
            ('Entry.padding',dict(sticky='nsew',children=[
                ('Entry.textarea',dict(sticky='nsew'))]))]))])
        st.configure('Guard.TEntry',padding=(p(11),p(9)),foreground=INK,fieldbackground=PAPER,
                     insertcolor=ACCENT,selectbackground=ACCENT,selectforeground=PAPER)

    def button(self, parent, text, action, kind='Normal', icon=None):
        btn=ttk.Button(parent,text=self.tr(text),command=action,style=kind+'.TButton',cursor='hand2')
        if text:
            self._captions[btn] = text
        if icon:
            rail = kind in ('Rail', 'Current')
            size, gap = (20, 10) if rail else (17, 5)
            btn.configure(image=(self.icon(icon, self.button_colors[kind], size, gap=gap),
                           'disabled', self.icon(icon, '#74838D', size, gap=gap)), compound='left')
        btn.bind('<Return>',lambda e: (btn.invoke(),'break')[1])
        return btn

    def label(self,parent,text='',size=14,color=INK,bold=False,bg=BG,**kw):
        label = tk.Label(parent,text=self.tr(text),bg=bg,fg=color,bd=0,padx=0,pady=0,
                         font=self.font(size,bold),anchor=kw.pop('anchor','w'),**kw)
        if text and 'textvariable' not in kw:
            self._captions[label] = text
        return label

    def badge_style(self,result):
        if result in ('成功','已上锁','已静默上锁','已重新上锁'):
            group,fg,bg='Good',GREEN,SOFT
        elif result in ('失败','遮挡失败','监控异常','过于频繁',NO_PIN_STATUS,'需设置 PIN'):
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
        cols = (('本地时间',169),('应用',135),('事件',125),('结果',150)) if history else (
                ('应用名称',246),('运行状态',122),('保护状态',156))
        super().__init__(host,show='headings' if history else ('tree','headings'),
                         height=3,selectmode='browse',takefocus=True,
                         columns=[k for k,_ in (cols if history else cols[1:])],
                         style='Log.Treeview' if history else 'Treeview')
        self.theme = theme
        self.history = history
        self.activate = activate
        self.badges = []
        self.results = {}
        self.empty_text = '暂无触发记录' if history else '还没有受保护的应用'
        self.row_height=p(38 if history else 52)
        self._scheduled = None
        self._headings = {}
        for i,(title,width) in enumerate(cols):
            index = '#0' if i==0 and not history else title
            self._headings[index] = title
            self.heading(index,text=theme.tr(title),anchor='w')
            minimum = (160, 85, 98, 130) if history else (152, 96, 140)
            self.column(index, width=p(width), minwidth=p(minimum[i]), anchor='w',
                        stretch=(i != 0 or not history))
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
        theme.on_language_change(self, self._retranslate)

    def _retranslate(self):
        for index, title in self._headings.items():
            self.heading(index, text=self.theme.tr(title))
        self.schedule()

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
            self.empty.configure(text=self.theme.tr(self.empty_text))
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
            if y+height > self.winfo_height():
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
            badge_style = self.theme.badge_style(value)
            glyph = {'Good': 'lock' if '上锁' in value else 'check', 'Error': 'error',
                     'Pending': 'clock', 'Waiting': 'clock'}.get(badge_style.split('.')[0])
            if value == '已取消':
                glyph = 'dismiss'
            fg = self.theme.style.lookup(badge_style, 'foreground')
            image = self.theme.icon(glyph, fg, 14, gap=3) if glyph else ''
            badge.configure(text=self.theme.tr(value), style=badge_style, image=image, compound='left')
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
            icon=self.theme.app_icon(name)
            state = self.theme.tr('运行中' if active else '未运行')
            row=dict(text='  '+name,image=icon,values=('   '+state,''),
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
            app = self.theme.tr(r['app']) if r['app'] in ('系统', '全部应用') else r['app']
            key=self.insert('','end',values=('   '+stamp,'   '+app,'   '+self.theme.tr(r['event']),''),
                            tags=('alternate',) if i%2 else ())
            self.results[key]=r['result']
        self.yview_moveto(offset)
        self.schedule()
