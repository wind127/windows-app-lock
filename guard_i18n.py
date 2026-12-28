"""Window Guard display strings. Keep persisted events and hotkeys in their original form."""

import ctypes as ct


LANGUAGES = ('auto', 'zh-CN', 'en')
# The activity badge and translation refer to this exact stored result.
NO_PIN_STATUS = '未设置密码'


def valid_language(value):
    return value if isinstance(value, str) and value in LANGUAGES else 'auto'


def system_language():
    """Use the current user's Windows display language, independent of regional formats."""
    try:
        langid = ct.windll.kernel32.GetUserDefaultUILanguage()
    except (AttributeError, OSError):
        return 'en'
    # PRIMARYLANGID(LANGID) keeps the low ten bits. All Chinese sublanguages
    # (including Simplified and Traditional) share LANG_CHINESE (0x04).
    return 'zh-CN' if langid & 0x3ff == 0x04 else 'en'


# Source strings double as the Simplified Chinese catalog. Translate at display
# time so the same profile and history work in both languages and older builds.
EN = {
    # Settings and tray
    '语言': 'Language',
    '跟随系统': 'System default',
    '打开设置': 'Open settings',
    '隐藏或解锁': 'Hide or unlock',
    '保护应用': 'Protected apps',
    '触发记录': 'Activity',
    '全局快捷键': 'Global hotkey',
    '关闭': 'Off',
    '设置 PIN': 'Set PIN',
    '更改 PIN': 'Change PIN',
    '收起到托盘': 'Hide to tray',
    '退出': 'Exit',
    '添加应用': 'Add app',
    '立即上锁': 'Lock now',
    '解锁全部': 'Unlock all',
    '移除': 'Remove',
    '已选择 1 个应用': '1 app selected',
    '选择应用后可移除': 'Select an app to remove it',
    '点击「添加应用」开始设置': 'Click “Add app” to start',
    '已上锁 {locked} / {total}': 'Locked {locked} / {total}',
    '先设置 PIN': 'Set a PIN first',
    '设置后即可隐藏并锁定应用。': 'Set a PIN to hide and lock apps.',
    '添加要保护的应用': 'Add apps to protect',
    '从正在运行的程序中选择。': 'Choose from running apps.',
    '再次单击托盘图标，输入一次 PIN 恢复。': 'Click the tray icon and enter your PIN.',
    '单击托盘图标或按快捷键隐藏并上锁。': 'Hide and lock via the tray icon or hotkey.',
    '请先设置 PIN，再使用静默上锁。': 'Set a PIN before locking apps.',
    '打开要保护的程序，然后选择「添加应用」。': 'Open the app you want to protect, then click “Add app”.',
    '快捷键 {key}。': 'Hotkey {key}.',
    '双击托盘图标打开设置。': 'Double-click the tray icon for settings.',
    '有窗口未能隐藏，请检查应用权限。': 'Some windows could not be hidden. Check app permissions.',
    '{name} 注册失败，可能已被占用。请改选快捷键。': '{name} is unavailable. Choose another hotkey.',
    '托盘暂不可用，已显示主界面。': 'The tray is unavailable. Settings are open instead.',
    '系统窗口通知不可用，已采用轮询。': 'Window notifications are unavailable. Polling for changes.',
    '无法保存锁定状态。退出后状态可能丢失。': 'Could not save the lock state. It may be lost on exit.',
    '本次记录写入失败，请检查磁盘空间和目录权限。': 'Could not log this event. Check disk space and folder permissions.',
    '监控异常，请检查窗口保护状态。': 'Window monitoring failed. Check your protected apps.',

    # Tables, including events from earlier versions
    '应用名称': 'Application',
    '运行状态': 'Status',
    '保护状态': 'Protection',
    '运行中': 'Running',
    '未运行': 'Not running',
    '还没有受保护的应用': 'No protected apps yet',
    '需设置 PIN': 'PIN required',
    '正在验证': 'Verifying',
    '已上锁': 'Locked',
    '下次隐藏时上锁': 'Locks on hide',
    '等待上锁': 'Ready to lock',
    '打开日志目录': 'Open log folder',
    '无法打开日志目录。': 'Could not open the log folder.',
    '近 30 天内的最新 200 条记录，按本地时间倒序排列。': 'Latest 200 events from the last 30 days, newest first in local time.',
    '记录仅保存在本机，不含 PIN 或窗口标题。': 'Logs stay on this device and exclude PINs and window titles.',
    '全部': 'All',
    '成功': 'Success',
    '失败': 'Failed',
    '已取消': 'Canceled',
    '{count} 条': '{count} events',
    '暂无触发记录': 'No activity yet',
    '没有符合筛选条件的记录': 'No matching events',
    '本地时间': 'Local time',
    '应用': 'App',
    '事件': 'Event',
    '结果': 'Result',
    '系统': 'System',
    '全部应用': 'All apps',
    '离席保护': 'Lock apps',
    NO_PIN_STATUS: 'No PIN',
    '已静默上锁': 'Locked',
    '程序已退出': 'App exited',
    '已重新上锁': 'Relocked',
    '窗口保护': 'Hide window',
    '遮挡失败': 'Hide failed',
    '监控异常': 'Monitor error',
    '手动解锁': 'Manual unlock',
    '窗口唤回': 'Window shown',
    '待验证': 'PIN required',
    '身份验证': 'PIN check',
    '过于频繁': 'Rate limited',
    '无待验证请求': 'No request',
    '窗口恢复': 'Restore',
    '新增窗口请求最小化': 'Minimize sent',

    # Authentication and profile management
    '验证身份 · Window Guard': 'Verify identity · Window Guard',
    '解锁全部应用': 'Unlock all apps',
    '输入一次 PIN，解锁 {count} 个应用。': 'Enter your PIN once to unlock {count} apps.',
    '仅恢复由 Window Guard 隐藏的窗口。': 'Restores only windows hidden by Window Guard.',
    '取消': 'Cancel',
    '确认': 'Confirm',
    '尝试次数过多，请在 {seconds} 秒后重试。': 'Too many attempts. Retry in {seconds} seconds.',
    '可以重新输入 PIN。': 'You can try your PIN again.',
    'PIN 不正确，应用仍处于锁定状态。': 'Incorrect PIN. Apps are still locked.',
    '尝试次数过多，请稍后重试。': 'Too many attempts. Try again later.',
    '验证身份': 'Verify identity',
    '请输入当前 Window Guard PIN。': 'Enter your current Window Guard PIN.',
    'PIN 不正确或尝试过于频繁。': 'Incorrect PIN or too many attempts.',
    '保存失败，请检查目录权限。': 'Could not save settings. Check folder permissions.',
    '设置新 PIN': 'Set a new PIN',
    '请输入 4 至 12 位数字。': 'Enter 4 to 12 digits.',
    'PIN 必须为 4 至 12 位数字。': 'Your PIN must contain 4 to 12 digits.',
    '确认新 PIN': 'Confirm new PIN',
    '请再输入一次刚才设置的 PIN。': 'Enter your new PIN again.',
    '两次输入不一致，未保存。': 'The PINs did not match. No changes were saved.',
    '已更新 Window Guard PIN。': 'Window Guard PIN updated.',
    '此程序属于系统或保护工具，请选择普通应用。': 'System and security tools cannot be added. Choose another app.',
    '此程序已在保护列表中。': 'This app is already protected.',
    '移除 {app} 的保护并恢复由本程序收起的窗口？': 'Stop protecting {app} and restore the windows hidden by Window Guard?',
    '另一个版本的 Window Guard 正在运行。请先从它的托盘菜单退出。': 'Another version of Window Guard is running. Exit it from its tray menu first.',
    '配置格式错误': 'Invalid configuration format',
    'PIN 配置异常，请先核实原版设置。': 'Invalid PIN settings. Check the original configuration.',
    '无法读取或保存本地配置，请检查数据目录和应用配置。未覆盖损坏的文件。': (
        'Could not read or save settings. Check the data folder and app configuration. '
        'Damaged files were left intact.'),

    # Running app picker
    '添加应用 · Window Guard': 'Add app · Window Guard',
    '选择正在运行的应用': 'Choose a running app',
    '按程序名或窗口标题搜索。添加后，该程序的所有窗口都将受保护。': (
        'Search by app name or window title. All windows of the selected app will be protected.'),
    '  搜索': '  Search',
    '搜索': 'Search',
    '程序名称': 'App name',
    '窗口标题': 'Window title',
    '程序路径': 'App path',
    '选中应用后可查看完整路径': 'Select an app to see its full path',
    '{count} 个窗口': '{count} windows',
    '没有匹配的窗口，请换个关键词': 'No matching windows. Try another search.',
    '没有可添加的窗口。打开应用后点「刷新」。': 'No windows available. Open an app and click “Refresh”.',
    '刷新': 'Refresh',
}

_SINGULAR = {
    '{count} 条': '{count} event',
    '{count} 个窗口': '{count} window',
    '输入一次 PIN，解锁 {count} 个应用。': 'Enter your PIN to unlock {count} app.',
    '尝试次数过多，请在 {seconds} 秒后重试。': 'Too many attempts. Retry in {seconds} second.',
}


class I18n:
    def __init__(self, preference='auto'):
        self.set_language(preference)

    def set_language(self, value):
        self.preference = valid_language(value)
        self.language = system_language() if self.preference == 'auto' else self.preference

    def __call__(self, text, **values):
        if self.language == 'en':
            if text in _SINGULAR and values.get('count', values.get('seconds')) == 1:
                text = _SINGULAR[text]
            else:
                text = EN.get(text, text)
        return text.format(**values) if values else text
