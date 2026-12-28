"""Non-blocking application picker for the Window Guard desktop."""

import tkinter as tk
from tkinter import ttk

import window_guard as wg
from guard_ui import ACCENT, BG, DIM, INK, PAPER


def choose_app(root, view, exclude: set[str], on_choose) -> None:
    """Choose one visible application after the caller has authorized the change."""
    v, p, tr = view, view.px, view.tr
    w = wg.new_window(root)
    w.transient(root)
    w.configure(bg=BG)
    sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
    width, height = min(p(740), sw - 30), min(p(540), sh - 70)
    x = root.winfo_rootx() + (root.winfo_width() - width) // 2
    y = root.winfo_rooty() + (root.winfo_height() - height) // 2
    x, y = max(0, min(x, sw - width)), max(0, min(y, sh - height - 50))
    w.geometry(f'{width}x{height}+{x}+{y}')
    w.minsize(min(p(530), width), min(p(400), height))

    body = ttk.Frame(w, padding=p(20))
    body.pack(fill='both', expand=True)
    v.label(body, '选择正在运行的应用', 19, INK, True).pack(anchor='w')
    description = v.label(body, '按程序名或窗口标题搜索。添加后，该程序的所有窗口都将受保护。',
                          13, DIM, justify='left', wraplength=width-p(40))
    description.pack(anchor='w', pady=(p(5), p(14)))
    body.bind('<Configure>', lambda event: description.configure(wraplength=max(1, event.width-p(40))))
    bar = ttk.Frame(body)
    bar.pack(fill='x', pady=(0, p(12)))
    v.label(bar, '  搜索', 13, DIM, image=v.icon('search', DIM, 17),
            compound='left').pack(side='left')
    query = tk.StringVar(w)
    search = ttk.Entry(bar, style='Guard.TEntry', font=v.font(14), textvariable=query)
    search.pack(side='left', fill='x', expand=True, padx=p(10))

    panel = ttk.Frame(body, style='Panel.TFrame', padding=p(8))
    table = ttk.Treeview(panel, columns=('name', 'title'), show='headings',
                         style='Log.Treeview', selectmode='browse', height=4)
    columns = [('name', '程序名称', 198), ('title', '窗口标题', 270)]
    for col, title, size in columns:
        table.column(col, width=p(size), minwidth=p(110), anchor='w', stretch=col == 'title')
    scroll = ttk.Scrollbar(panel, orient='vertical', command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    table.pack(fill='both', expand=True)
    empty = v.label(table, size=13, color=DIM, bg=PAPER, anchor='center')

    details = ttk.Frame(body)
    v.label(details, '程序路径', 13, DIM).pack(side='left', padx=(0, p(10)))
    path = tk.StringVar(w)
    location = tk.Entry(details, textvariable=path, state='readonly', font=v.font(13),
                        readonlybackground=BG, bd=0, highlightthickness=0,
                        selectbackground=ACCENT, selectforeground=PAPER)
    location.pack(fill='x', expand=True)
    footer = ttk.Frame(body)
    footer.pack(side='bottom', fill='x')
    details.pack(side='bottom', fill='x', pady=(p(12), p(16)))
    panel.pack(fill='both', expand=True)
    count = v.label(footer, size=13, color=DIM)
    count.pack(side='left')
    apps, rows = [], {}

    def selected(event=None):
        keys = table.selection()
        row = rows.get(keys[0]) if keys else None
        accept.state(['!disabled'] if row else ['disabled'])
        accept.configure(cursor='hand2' if row else 'arrow')
        path.set(row['path'] if row else tr('选中应用后可查看完整路径'))
        location.configure(fg=INK if row else DIM, takefocus=bool(row))
        location.xview_moveto(1 if row else 0)

    def summary():
        count.configure(text=tr('{count} 个窗口', count=len(rows)))
        if rows:
            empty.place_forget()
        else:
            empty.configure(text=tr('没有匹配的窗口，请换个关键词' if apps else
                                    '没有可添加的窗口。打开应用后点「刷新」。'))
            empty.place(relx=.5, rely=.5, y=p(13), anchor='center')

    def retranslate():
        # Do not re-enumerate windows or replace rows when changing languages.
        w.title(tr('添加应用 · Window Guard'))
        for col, title, _ in columns:
            table.heading(col, text=tr(title), anchor='w')
        if not table.selection():
            path.set(tr('选中应用后可查看完整路径'))
        summary()

    def render(*_):
        term = query.get().strip().casefold()
        table.delete(*table.get_children())
        rows.clear()
        for app in apps:
            name, title = app['name'], app['title']
            if term in name.casefold() or term in title.casefold():
                key = table.insert('', 'end', values=('   ' + name, '   ' + title))
                rows[key] = app
        summary()
        selected()

    def refresh(event=None):
        apps[:] = [app for app in wg.visible_apps()
                   if app['path'] and app['name'].casefold() not in exclude]
        render()
        return 'break'

    def choose(event=None):
        keys = table.selection()
        if keys and keys[0] in rows:
            row = rows[keys[0]]
            w.destroy()
            on_choose(row['name'], row['path'])
        return 'break'

    def double_click(event):
        key = table.identify_row(event.y)
        if key in rows and table.identify_region(event.x, event.y) == 'cell':
            table.selection_set(key)
            return choose()
        return 'break'

    def move_to_list(event):
        if rows:
            key = next(iter(rows))
            table.focus_set()
            table.focus(key)
            table.selection_set(key)
            table.see(key)
        return 'break'

    def focus_search(event=None):
        search.focus_set()
        search.selection_range(0, 'end')
        return 'break'

    v.button(bar, '刷新', refresh, 'Outline').pack(side='right')
    accept = v.button(footer, '添加应用', choose, 'Main', 'plus')
    accept.pack(side='right')
    v.button(footer, '取消', w.destroy, 'Outline').pack(side='right', padx=(0, p(9)))
    table.bind('<<TreeviewSelect>>', selected)
    table.bind('<Double-1>', double_click)
    table.bind('<Return>', choose)
    search.bind('<Down>', move_to_list)
    search.bind('<Return>', move_to_list)
    w.bind('<Control-f>', focus_search)
    w.bind('<F5>', refresh)
    w.bind('<Escape>', lambda e: w.destroy())
    token = query.trace_add('write', render)
    search.bind('<Destroy>', lambda e: query.trace_remove('write', token))
    v.on_language_change(w, retranslate)
    retranslate()
    refresh()
    focus_search()
