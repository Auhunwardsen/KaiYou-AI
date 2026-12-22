# Markdown learning and local research

## Choose what belongs in search

Import only the files you want available in this profile. KaiYou’s own current guides use a [catalog](../../docs/catalog.json) for automatic selection. A manual import is a separate decision. Importing a whole development checkout can put old specifications, unverified proposals and private reports into results. Prefer maintained sources and check their revision.

## Add an entire set of notes

1. Open Knowledge and select Import Markdown files to choose multiple files, or Import Markdown folder to scan subfolders. The folder picker skips hidden dot folders, common build directories and links. Use original files in UTF-8 with .md or .markdown extensions.
2. Wait for the file and passage counts. The import runs in the background. Limits are 32 MiB per file and 5,000 files per selection. Split larger collections by subject. Empty, inaccessible and invalid documents are reported. Earlier entries remain if a replacement fails.
3. Search Knowledge or type /research local followed by a topic in Chat. For a repeatable check import Samples/Research notes.md and ask /research local pocketgroove. Check the cited excerpt against the source.
4. Reimport a changed document to replace its earlier passages. Use /knowledge to inspect sources and /knowledge remove followed by the exact path to forget a source. The original document stays on disk. Removing indexed text leaves prior chat transcripts intact.

The picker imports a snapshot. Keep files in a stable folder. The existing /learn command can monitor an entire folder including supported non-Markdown formats. Choose that command only when you want those other types included. Do not import secrets. Local research searches the current profile index. Regular model conversations can use relevant passages as context. Keep the model endpoint local for private work.

Commands, hyperlinks and code blocks in notes are reference text. Importing them does not run commands, install tools, change preferences or browse linked pages.

## Turn a notebook into a course

Open Learning controls and choose Study Markdown. Import Samples/Research notes.md. Select Books, enter its number and choose Open book. Select a numbered topic to see its main points. Choose Check, type an answer and submit it. Review lists missed topics. Use the source excerpt to explain the point in your own words.

Use a title for the course, subtitles for lessons and lower headings for sections. An optional /learn after the heading marker labels a study topic. Put each explicit question and answer on separate lines.

    # Music production
    ## /learn Drum timing
    Keep the melody at 142 BPM while varying the groove.
    Q: Which tempo stays fixed?
    A: 142 BPM
    ### Listening check
    Compare both takes at equal volume.

In Chat, enter /learn followed by a Markdown path to index it and start a check. Use /learn books, /learn book 1, /learn topics, /learn topic 2, /learn check 2, /learn answer 142 BPM and /learn review. Use /learn topics 2 for the second page. Check scores compare normalized text with a reference answer. They measure recall. A valid paraphrase can differ from the expected wording. The local outline extracts up to 512 topics, five points and three checks per topic. Explicit Q and A pairs are preferred. Keep important facts in short paragraphs. Split larger courses into separate notebooks. The full search index is separate from these study limits.

## Parallel study and updates

Set Local learners under Hub settings, then choose Run team. Local tasks divide the selected outline into batches. They pool key terms, look for shared topics, and suggest related sections to compare. Shared notes and /learn shared retrieve the same report across chats in this profile. Use /learn shared 9 to continue at topic 9. This works offline with up to 15 jobs and four concurrent threads per pool. The jobs analyze text and do not start independent language models or spend API credits.

Choose Watch edits or /learn watch for the active file. While idle the hub checks modification times and reimports changed files, up to ten per cycle. Stop watching with /learn unwatch. Pausing Local learners also pauses watched study refresh. Unchanged files keep scores and shared notes. Changed content resets that notebook's recall results and invalidates its old report. Choose Run team to rebuild. If the source disappears the last indexed copy remains until you forget it.

Outlines, watch flags, scores, pending checks and shared notes live in the study table of the profile database. Removing a knowledge source also removes its study data. Learning does not change application code or overwrite original notes.
