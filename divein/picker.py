"""Keyboard-driven host picker; leaves the terminal before prompts or SSH."""
from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.widgets import TextArea
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth
from .session import current_master


def fit(text, width):
    text = ''.join(char for char in str(text) if char.isprintable())
    if get_cwidth(text) > width:
        shortened = ''
        for char in text:
            if get_cwidth(shortened + char) > max(0, width - 1):
                break
            shortened += char
        text = shortened + '…'
    return text + ' ' * max(0, width - get_cwidth(text))


def filtered_hosts(database, query):
    words = query.casefold().split()
    entries = [(identifier, host) for identifier, host in database.items()
               if all(word in ' '.join(str(host.get(field, '')) for field in
                                       ('nickname', 'username', 'host', 'port', 'group')).casefold()
                      or word == str(identifier) for word in words)]
    return sorted(entries, key=lambda item: (not item[1].get('favorite', False),
                                            -item[1].get('last_connected', 0), item[0]))


def pick_host(database, query='', selected_id=None):
    state = {'index': 0}
    search = TextArea(text=query, height=1, prompt='Search › ', multiline=False)
    initial = filtered_hosts(database, query)
    state['index'] = next((i for i, (key, _) in enumerate(initial) if key == selected_id), 0)
    bindings = KeyBindings()

    def entries():
        return filtered_hosts(database, search.text)

    def selected():
        rows = entries()
        if not rows:
            return None
        state['index'] = max(0, min(state['index'], len(rows) - 1))
        return rows[state['index']][0]

    def render():
        rows = entries()
        selected()
        if not rows:
            return [('class:muted', '\n  No matching hosts. Clear search with Esc, or Ctrl+A to add.\n')]
        height = max(3, app.output.get_size().rows - 9)
        start = max(0, state['index'] - height + 1)
        width = max(40, app.output.get_size().columns - 1)
        name_width = min(24, max(10, width // 4))
        connection_width = max(12, width // 3)
        detail_width = max(1, width - 13 - name_width - connection_width)
        header = f"    ID   {fit('HOST', name_width)}  {fit('CONNECTION', connection_width)}  {fit('GROUP / AUTH', detail_width)}\n"
        result = [('class:muted', header)]
        for index, (identifier, host) in enumerate(rows[start:start + height], start):
            active = index == state['index']
            nickname = host.get('nickname') or host['host']
            auth = 'key' if host.get('ssh_key') else 'password'
            if host.get('password') or (host.get('encrypted_password') and host.get('encryption_version', 1) != 2):
                auth = 'needs migration'
            connection = f"{host['username']}@{host['host']}:{host['port']}"
            detail = f"{host.get('group', '')} / {auth}".strip(' /')
            label = f"{'›' if active else ' '} {'★' if host.get('favorite') else ' '} {identifier:<4} {fit(nickname, name_width)}  {fit(connection, connection_width)}  {fit(detail, detail_width)}\n"
            # Formatted fragments are literal text, never interpreted as markup.
            result.append(('class:selected' if active else '', label))
        result.append(('class:muted', f'\n  {len(rows)} of {len(database)} hosts · favorites first, then recently connected\n'))
        return result

    def search_changed(_):
        state['index'] = 0
        app.invalidate()

    search.buffer.on_text_changed += search_changed

    @bindings.add('up')
    def up(event):
        state['index'] = max(0, state['index'] - 1)

    @bindings.add('down')
    def down(event):
        state['index'] = min(max(0, len(entries()) - 1), state['index'] + 1)

    @bindings.add('enter')
    def connect(event):
        if selected() is not None:
            event.app.exit(result=('connect', selected(), search.text))

    @bindings.add('escape')
    def escape(event):
        if search.text:
            search.text = ''
        else:
            event.app.exit(result=('quit', None, ''))

    for key, action in [('c-a', 'add'), ('c-e', 'edit'), ('c-d', 'delete'), ('c-f', 'favorite'),
                        ('c-g', 'group'), ('c-l', 'lock'), ('c-q', 'quit'), ('c-c', 'quit')]:
        def handler(event, action=action):
            if action in ('add', 'quit', 'lock') or selected() is not None:
                event.app.exit(result=(action, selected(), search.text))
        bindings.add(key)(handler)

    status = 'Unlocked for this session' if current_master() else 'Locked · key connections need no master password'
    root = HSplit([
        Window(FormattedTextControl([('class:title', ' DiveIn  /  SSH hosts\n'), ('class:muted', ' ' + status)]), height=3),
        search,
        Window(FormattedTextControl(render)),
        Window(FormattedTextControl(' ↑↓ Select · Enter Connect · Esc Clear / Quit\n Ctrl+A Add · Ctrl+E Edit · Ctrl+D Delete · Ctrl+F Favorite\n Ctrl+G Group · Ctrl+L Lock · Ctrl+Q Quit'), height=3),
    ])
    app = Application(layout=Layout(root, focused_element=search), key_bindings=bindings,
                      full_screen=True, mouse_support=False,
                      style=Style.from_dict({'title': 'bold ansicyan', 'muted': 'ansibrightblack',
                                             'selected': 'bg:ansicyan ansiblack bold'}))
    return app.run()
