"""Native hub menus. Registry commands are drafts until the user sends one."""
import tkinter as tk
from tkinter import messagebox

from kaiyou import __version__, uikit


def groups(commands):
    result = {}
    for item in commands:
        name = item.get("cmd", "").strip()
        if name:
            result.setdefault(item.get("group") or "Other", []).append(name)
    return {key: sorted(set(names), key=str.casefold)
            for key, names in sorted(result.items(), key=lambda pair: pair[0].casefold())}


def install(hub):
    win = hub.win
    bar = tk.Menu(win, tearoff=False)
    hub.menu = bar
    def menu(title, parent=bar):
        child = tk.Menu(parent, tearoff=False)
        parent.add_cascade(label=title, menu=child)
        return child

    def chat():
        return hub.navigate("chat")

    def item(parent, title, action, key=None, shift=False):
        def invoke(event=None):
            action()
            return "break"
        if key:
            uikit.accel(win, key, invoke, shift)
        parent.add_command(label=title, command=invoke,
                           accelerator=uikit.label(key, shift) if key else "")

    def about():
        messagebox.showinfo("About KaiYou", f"KaiYou {__version__}\nMade by JoyStick\n\n"
                            "Local workspace for research, music and design.", parent=win)

    def draft(cmd):
        app = chat()
        if app._input_text().strip() and not messagebox.askyesno(
                "Replace draft?", "Replace the unsent message with this command?", parent=win):
            return
        app.fill_input("/" + cmd.lstrip("/") + " ")

    def quit_hub():
        callback = win.protocol("WM_DELETE_WINDOW")
        if callback:
            win.tk.call(callback)
        else:
            win.destroy()

    if uikit.is_mac():
        apple = tk.Menu(bar, name="apple", tearoff=False)
        bar.add_cascade(label="KaiYou", menu=apple)
        item(apple, "About KaiYou", about)
        win.createcommand("tk::mac::ShowPreferences", lambda: hub.navigate("settings"))
        win.createcommand("tk::mac::Quit", quit_hub)
    file = menu("File")
    item(file, "New chat", lambda: chat().new_chat(), "n")
    item(file, "Attach files…", lambda: chat().analyze_file(), "o")
    item(file, "Import notes into Knowledge…", lambda: hub.navigate("library")._choose_markdown())
    file.add_separator()
    item(file, "Hub settings", lambda: hub.open_from_keyboard("settings"), "comma")
    item(file, "Workspace settings…", hub.workspace_settings)
    if not uikit.is_mac():
        file.add_separator()
        item(file, "Exit", quit_hub)
    edit = menu("Edit")
    for label, event, key in (("Cut","Cut","x"), ("Copy","Copy","c"), ("Paste","Paste","v"),
                              ("Select all","SelectAll","a")):
        def generate(event=event):
            target = win.focus_get()
            if target:
                target.event_generate(f"<<{event}>>")
        edit.add_command(label=label, command=generate, accelerator=uikit.label(key))
    view = menu("View")
    for pos, (key, (_, title, _)) in enumerate(hub.buttons.items(), 1):
        view.add_command(label=title, accelerator=f"{hub.alt}+{pos%10}", command=lambda key=key: hub.navigate(key))
    view.add_separator()
    item(view, "Project monitor", hub.monitor)
    item(view, "Generation jobs…", hub.show_jobs)
    tools = menu("Commands")
    item(tools, "Find a command…", lambda: chat().open_palette_button(), "p", True)
    item(tools, "Focus message", lambda: chat()._focus_input(), "k")
    tools.add_separator()
    def rebuild():
        tools.delete(3, "end")
        for child in list(tools.winfo_children()):
            child.destroy()
        for group, commands in groups(hub.svc.commands()).items():
            section = menu(group, tools)
            for cmd in commands:
                section.add_command(label=cmd, command=lambda cmd=cmd: draft(cmd))
    tools.configure(postcommand=rebuild)
    help_menu = menu("Help")
    item(help_menu, "Local model status", lambda: chat().send("/status"))
    item(help_menu, "Command help", lambda: chat().send("/help"))
    item(help_menu, "About KaiYou", about)
    win.configure(menu=bar)
    from . import hub_desktop
    hub_desktop.install(hub, view)
