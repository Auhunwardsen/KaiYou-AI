# Desktop UI rules

These requirements apply to KaiYou and FL Companion. Follow the native desktop requirements in [Rules](PRODUCT_RULES.md). The original review was a source inspection on 19 December 2026. Treat its status labels as a baseline.

The [shell resize test](../../kaiyou-app/tests/test_hub_menu.py) checks title restoration and control visibility at narrow and wide sizes. The header measures button widths and can use icons when the labels crowd the title. Real scaling, live theme changes and sustained streaming latency still need device checks.

## Current adoption and open checks

Dashboard and chat use shared loading indicators. Dashboard also uses notifications and visualizes activity in World Tree. This view reports recorded events. It cannot establish that a job succeeded. T-22 remains open for live theme, keyboard and display scaling checks. T-48 measures responsiveness during streaming and media work. See the [language experiments](LANGUAGE.md) before changing UI technology.

## 1. Workspace and windows

| Rule | Status |
|---|---|
| Left sidebar for navigation and files, work area in the center, collapsible right panel for properties | Partial: the Hub has a collapsible details panel for selected chats and saved items; other windows still need their own context |
| Draggable splitters between panes | Partial: the Hub sidebar and details panel have keyboard-accessible, saved-width splitters; the icon rail is fixed |
| Remember size, position, monitor and open/closed panels | Partial: main window size, position, maximized state, sidebar and Hub details panel are saved; a position on a missing monitor is pulled back on screen (logic tested, not tried with real monitors) |
| Crisp at 125% and 150% scaling, 4K and ultrawide | Partial: text scale setting and DPI awareness mode 1 (system); moving between monitors with different scaling is untested |

## 2. Follow each operating system

| Rule | Status |
|---|---|
| Native close/minimize/maximize controls and a standard top menu bar for global commands | Hub menus rebuild Commands from the service registry |
| Cmd on macOS, Ctrl on Windows and Linux, from one shared helper | Hub, Editor and Skin Studio use the shared helper. Companion also supports standalone launch |
| Dialog buttons in the platform's order (macOS: Cancel on the left of the main button; Windows: Cancel on the right) | Platform ordering applied to shared dialogs and creative tools. macOS needs device testing |
| Native file pickers and file drag and drop | Partial: drag and drop is Windows only |
| Tray icon for background work | Windows opt-in under View. Closing the Hub exits |
| Follow the system light/dark theme, with a manual override | Shared active theme in Hub, Dashboard, Editor, profiles and Skin Studio |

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
5. No emojis. Use the icon set in `kaiyou/icons.py`.
6. Check at 100%, 125% and 150% scaling and at the smallest allowed window size.

## 6. Build order

The Hub uses the T-06 command registry. Windows checks cover first-use monitor navigation, repeated menu population, tray registration and Skin Studio pane saving. Check physical monitor transfers, OS notification delivery and other platforms separately.

1. Shortcut helper (Ctrl/Cmd), tooltips with shortcuts, dialog button order. Small, and everything else uses them.
2. Splitters, saved pane widths, off-screen window recovery.
3. Menu bar built from the capability registry (T-06), so menus, palette and help never disagree.
4. Light theme and following the system theme.
5. Hub right-hand details panel, then the tray icon. Extend the same layout to other windows as their workflows need it.
