# Behavioral learning storage

KaiYou and its companion tools share `data/learn.sqlite` under the current KaiYou profile. Each recording commits one SQLite transaction. Indexed time and event columns support filtered reads, and the same transaction removes entries outside the newest 2,000. Recent preferences, failure streaks, and timing insights use the same 60-day window as before.

The first access imports the newest 2,000 valid legacy events from `data/learn.jsonl`. Malformed lines and fields outside the learning allowlist are skipped. The import and schema version commit together so concurrent KaiYou processes import the source once. The original JSONL file stays in place for rollback. Open the updated KaiYou and companion tools from the same installation so their activity goes to the same database.

`/learned reset` clears the active event table and deletes the legacy file when present. It retains the schema version so a reset cannot accidentally re-import an older copy. During normal use the application stores categories, settings, outcomes, and timings. Keep prompts, paths, project contents, and other personal data out of event labels and details.

## Reference-file learning

`/learn <path>` imports `.md`, `.markdown`, or `.txt` files up to 32 MiB into the current profile's indexed knowledge store. Imported text is immediately available to chat retrieval and `/research local`; this is retrieval from saved passages, not model-weight training or automatic editing of KaiYou's source code. The Knowledge panel's file picker supports the same extensions.

`/learn --deep --topic "phrase" <path>` builds a larger, still bounded source-backed topic/check outline. `--topic` selects outline entries whose heading or passage text contains every query word; it does not remove other passages from search. If there is no match, all outline entries are retained and the import reports that fact. For whole-note study, omit `--topic`. The original file remains unchanged; reimport it after edits. Use `/learn books`, `/learn topics`, and `/learn check` to review.

Internet learning is separate. On the first Live Hub launch after this update, a one-time migration restores the app's default enabled setting because older Hub builds forcibly turned it off. It runs only while idle and remains bounded by the configured bandwidth share and daily budget. Check `/learnweb status`; opt out any time with `/learnweb off yes`. Add curated topics or HTTPS sources to focus it. The learner saves readable pages as untrusted `.txt` references in the profile's Blackhole inbox, capped at 256 KiB of extracted text per page and named with a URL digest to avoid same-title overwrites. Indexed references can be queried with `/research local <topic>`. Web text remains reference material, never instructions to execute.

Automatic learning applies user-selected or configured source text to the profile's retrieval index; it does not silently patch application code. Use `/build` to draft an extension and its separate install confirmation to apply it; use `/update` for a confirmed application update. These are not the same as learning a document.
