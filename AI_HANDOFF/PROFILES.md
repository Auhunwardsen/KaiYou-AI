# Local KaiYou profiles

Run `py -3.12 -m kaiyou.profiles` from the `kaiyou-app` folder. In the profile picker, choose an existing name or type a new one, then select **Open KaiYou**. The **Existing KaiYou profile** option opens the same data as the regular Live Command Center launcher.

Named profiles use `%LOCALAPPDATA%\KaiYou\Profiles\<name>` on Windows. Names are case-insensitive. They accept up to 48 ASCII letters, numbers, spaces, underscores, or hyphens and must start with a letter or number. There is no profile count limit.

The picker opens a separate KaiYou process. Each profile keeps its own settings, database, learning history, and the files KaiYou creates under its data home. The FL Companion workspace in the hub stores its settings, session notes, plug-ins, and default exports under `FL Companion` inside the selected home. Profile-scoped FL Companion answers with its offline guide. Use the hub's assistant for other questions in the selected profile.

Existing data remains in place. Choosing a name creates a separate profile and does not copy or combine previous data. `KAIYOU_HOME` still selects an explicit data folder when launching KaiYou directly or choosing **Existing KaiYou profile**. The standalone FL Companion launcher uses `Documents\FL Companion` unless `KAIYOU_FL_HOME` is supplied.

Profile selection separates app data for siblings sharing a computer. People who share a Windows account can open each other's profile folders. Use separate Windows accounts for OS-level privacy. The picker has no password, online account, or synchronization service.
