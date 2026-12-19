# Desktop UI rules

Supplied by the owner on 2026-12-19. They apply to every window in KaiYou and FL Companion. Where they meet an
older standing rule in `03_RULES_AND_DECISIONS.md`, the standing rule wins (see "Framework" below).

Status was checked by reading `nova-ai/nova/gui.py` on `development`, 2026-12-19. It has not been checked by
running the app on macOS or Linux. "Missing" means no code for it was found.

## 1. Workspace and windows

| Rule | Status |
|---|---|
| Left sidebar for navigation and files, work area in the center, collapsible right panel for properties | Partial: rail and sidebar exist; no right panel |
| Draggable splitters between panes | Partial: the sidebar edge drags and its width is saved; the icon rail is fixed and there is no right panel |
| Remember size, position, monitor and open/closed panels | Partial: main window size, position, maximized and sidebar are saved, and a position on a missing monitor is pulled back on screen (logic tested, not tried with real monitors) |
| Crisp at 125% and 150% scaling, 4K and ultrawide | Partial: text scale setting and DPI awareness mode 1 (system); moving between monitors with different scaling is untested |

## 2. Follow each operating system

| Rule | Status |
|---|---|
| Native close/minimize/maximize controls and a standard top menu bar for global commands | Partial: native controls; menu bar missing |
| Cmd on macOS, Ctrl on Windows and Linux, from one shared helper | Partial: `nova/uikit.py`, used by the main window; Editor, Skin Studio and the hub still bind Ctrl only |
| Dialog buttons in the platform's order (macOS: Cancel on the left of the main button; Windows: Cancel on the right) | Partial: done for main window dialogs; Editor and Skin Studio unchanged |
| Native file pickers and file drag and drop | Partial: drag and drop is Windows only |
| Tray icon for background work | Missing |
| Follow the system light/dark theme, with a manual override | Partial: main window and its dialogs (`nova/theme.py`); Editor, Dashboard and Skin Studio stay dark |

## 3. Keyboard and precision

| Rule | Status |
|---|---|
| Tab moves between controls, arrows move in lists, Esc closes dialogs | To check window by window |
| Searchable command palette on Ctrl/Cmd+K | Partial: Ctrl/Cmd+Shift+P opens the palette; Ctrl/Cmd+K puts the cursor in the message box |
| Right-click menus on items | Partial: conversation and item lists |
| Tooltips on icon-only buttons with the action and its shortcut, e.g. "Export (Ctrl+E)" | Done for the main window |

## 4. Framework

- **Stay on native tkinter for now.** It needs no extra install and all existing windows and tests use it.
- **Tauri and Electron are out.** Both draw the interface with web technology, which breaks "no web GUIs".
- **PySide6 (Qt) is the only listed option worth a trial**: it is Python, native and has docking panes. It is a
  large download and means rewriting every window, so it needs a measured one-window prototype and the owner's
  yes first.

## 5. Polish checklist for every UI change

1. One spacing scale, one set of fonts, colors only from the theme. No hard-coded colors in new code.
2. Every action reachable by mouse, keyboard and the command palette.
3. Nothing blocks the window: slow work runs in a worker, with progress and Stop.
4. Empty, loading and error states say what to do next, in plain words.
5. No emojis. Use the icon set in `nova/icons.py`.
6. Check at 100%, 125% and 150% scaling and at the smallest allowed window size.

## 6. Build order

Steps 1, 2 and 4 are built for the main window (2026-12-19). Step 3 is next; its registry (T-06) is ready.

1. Shortcut helper (Ctrl/Cmd), tooltips with shortcuts, dialog button order. Small, and everything else uses them.
2. Splitters, saved pane widths, off-screen window recovery.
3. Menu bar built from the capability registry (T-06), so menus, palette and help never disagree.
4. Light theme and following the system theme.
5. Right-hand panel, then the tray icon.
