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
| Searchable action palette with a distinct input shortcut | In chat, Ctrl/Cmd+Shift+P opens the palette and Ctrl/Cmd+K focuses the message box. Preserve both bindings unless an explicit migration is tested. |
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

## Command simplification and visual overhaul

T-61 sets the new design for the entire KaiYou Hub, including the main shell and Home. T-56 simplifies command discovery and T-57 extends the redesign across all applications. T-22 covers adoption of existing controls. Record each surface’s current behavior and follow a complete task before changing the layout.

| Surface | Proposed layout and navigation | End-to-end check |
| --- | --- | --- |
| First run, profiles, settings and help | Group setup by need. Show the active profile, optional dependencies and return path. | Start without a model, change a preference and return to the same project. |
| Main Hub shell and Home | Redesign branding, global navigation, project switcher, workspace launcher, recent work, status and recovery. Keep frequent actions visible and advanced controls searchable. | Start fresh or resume work, switch tools, return home and reopen the right project after restart. |
| Chat, knowledge and study | Stable destinations, focused work area and optional details. Keep recent items, search, sources and Back within reach. | Find a note, review its source and return to a draft without losing selection or scroll position. |
| Dashboard, World Tree, agents, jobs and monitors | Group by project and status. Separate observations, pending approvals, failures and completed outputs. | Follow a review to its evidence, stop a job and locate partial work. Keep the browser board and native viewers consistent about status. |
| Editor, Create, Skin Studio, 3D and Craft integration | Prioritize preview space, contextual tools, timeline where appropriate and collapsible properties. | Open, revise, preview and export without hunting through unrelated commands. Preserve unsaved edits during a failed export. |
| FL Companion and music tools | Prioritize transport, patterns, audition and export. Show the active output destination. | Preview a pattern, adjust it and export MIDI via keyboard and mouse. |
| PC tools, diagnostics, plugins and repair | Separate inspection from changes. Show affected items, consent and recovery before applying. | Inspect a proposed change and cancel without side effects. |
| Game Maker within the Hub | Connect a design brief, asset library, scene preview, play test and build results. | Trace an object back to its material and sound, replace one asset and return to the same scene. |

Apply the review to all owned windows, dialogs and companion surfaces. For external applications, redesign the KaiYou controls and handoff. Keep third-party editors under their own control.

1. Inventory commands, aliases and competing UI paths. For each intent record the current entry points, canonical action, permissions, arguments, help and compatibility tests. Surface a small set of relevant actions in context. Keep advanced actions discoverable through search and keyboard shortcuts.
2. Prototype navigation and primary tasks before styling. Define typography, spacing, icon meanings, contrast, focus, hover, motion preferences, feedback and error recovery. Make compact layouts usable with panels collapsed.
3. Compare current and proposed screens on the same tasks. Record steps, first-try success, wrong turns, keyboard-only completion, clipping and input latency. Test light and dark modes, minimum window sizes and 100%, 125% and 150% scaling. Capture synthetic screenshots and record unresolved gaps before accepting a surface.

## 6. Rollout

The Hub already uses the T-06 registry. Reuse existing shortcut helpers, splitters, saved dimensions, theme handling and window recovery where they work. Begin with the Hub and a complete chat-to-tool journey. Validate one creative workflow and one companion workflow before expanding. Track each remaining surface against the same criteria. Verify physical monitor transfers, OS notifications and platform-specific behavior separately.
