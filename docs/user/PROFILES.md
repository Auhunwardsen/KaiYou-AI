# Local KaiYou profiles

On Windows, open **KaiYou Hub.bat** in the suite root or run `python -m kaiyou.profiles` from `kaiyou-app` with the app dependencies installed. In the profile picker, choose an existing name or type a new one, then select **Open KaiYou**. The **Existing KaiYou profile** option opens the same data as the regular Live Command Center launcher.

The Live profile defaults to `%LOCALAPPDATA%\KaiYou\Live`. The classic window defaults to `~/KaiYou`. If your notes appear to be missing, compare the launcher and selected data home before importing them again.

Named profiles use `%LOCALAPPDATA%\KaiYou\Profiles\<name>` on Windows. Names are case-insensitive. They accept up to 48 ASCII letters, numbers, spaces, underscores, or hyphens and must start with a letter or number. There is no profile count limit.

The picker opens a separate KaiYou process. Each profile keeps its own settings, database, learning history, and the files KaiYou creates under its data home. The FL Companion workspace in the hub stores its settings, session notes, plug-ins, and default exports under `FL Companion` inside the selected home. Profile-scoped FL Companion answers with its offline guide. Use the hub's assistant for other questions in the selected profile.

Existing data remains in place. Choosing a name creates a separate profile and does not copy or combine previous data. `KAIYOU_HOME` still selects an explicit data folder when launching KaiYou directly or choosing **Existing KaiYou profile**. The standalone FL Companion launcher uses `Documents\FL Companion` unless `KAIYOU_FL_HOME` is supplied.

Profile selection separates app data for siblings sharing a computer. People who share a Windows account can open each other's profile folders. Use separate Windows accounts for OS-level privacy. The picker has no password, online account, or synchronization service.

## Before switching projects

Check the active data home before importing notes, accepting a repair or reviewing worker findings. Web learning starts off for new profiles. Check an existing profile’s setting with `/learnweb status`. A separate profile organizes local data under the same operating system permissions. It cannot isolate untrusted executable content.

## Moving or backing up a profile

Close the profile and its workers. Copy the entire data home to a dated backup, then test a separate copy before using it for new work. Keep source documents and project assets with their own backups. A [memory export](../architecture/LEARNING_STORAGE.md) omits some data, including taught files and embedding vectors. The [project board](../../project-board/README.md) also lives outside the profile.
