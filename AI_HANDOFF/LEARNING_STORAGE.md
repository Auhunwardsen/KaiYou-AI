# Behavioral learning storage

KaiYou and its companion tools share `data/learn.sqlite` under the current KaiYou profile. Each recording commits one SQLite transaction. Indexed time and event columns support filtered reads, and the same transaction removes entries outside the newest 2,000. Recent preferences, failure streaks, and timing insights use the same 60-day window as before.

The first access imports the newest 2,000 valid legacy events from `data/learn.jsonl`. Malformed lines and fields outside the learning allowlist are skipped. The import and schema version commit together so concurrent KaiYou processes import the source once. The original JSONL file stays in place for rollback. Open the updated KaiYou and companion tools from the same installation so their activity goes to the same database.

`/learned reset` clears the active event table and deletes the legacy file when present. It retains the schema version so a reset cannot accidentally re-import an older copy. During normal use the application stores categories, settings, outcomes, and timings. Keep prompts, paths, project contents, and other personal data out of event labels and details.
