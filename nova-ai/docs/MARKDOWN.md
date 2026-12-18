# Markdown learning and local research

## Add an entire set of notes

1. Open Knowledge and select Import Markdown files to choose multiple files, or Import Markdown folder to scan subfolders. The folder picker skips hidden dot folders, common build directories and links. Use original files in UTF-8 with .md or .markdown extensions.
2. Wait for the file and passage counts. The import runs in the background. Limits are 32 MiB per file and 5,000 files per selection. Split larger collections by subject. Empty, inaccessible and invalid documents are reported. Earlier entries remain if a replacement fails.
3. Search Knowledge or type /research local followed by a topic in Chat. For a repeatable check import Samples/Research notes.md and ask /research local pocketgroove. Check the cited excerpt against the source.
4. Reimport a changed document to replace its earlier passages. Use /knowledge to inspect sources and /knowledge remove followed by the exact path to forget a source. The original document stays on disk. Removing indexed text leaves prior chat transcripts intact.

The picker imports a snapshot. Keep files in a stable folder. The existing /learn command can monitor an entire folder including supported non-Markdown formats. Choose that command only when you want those other types included. Do not import secrets. Local research searches the current profile index. Regular model conversations can use relevant passages as context. Keep the model endpoint local for private work.

Commands, hyperlinks and code blocks in notes are reference text. Importing them does not run commands, install tools, change preferences or browse linked pages.
