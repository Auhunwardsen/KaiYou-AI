# Knowledge and learning storage

## Which record do I need?

| Question | Start with | Limit |
| --- | --- | --- |
| What preference did I save? | `/preferences` in this profile | Removing the preference leaves earlier chat messages intact. |
| What was in a file? | `/research local <topic>` and the original document | Reimport edits or enable the appropriate watcher. Indexing makes a copy. |
| What informed the last reply? | `/sources` in the conversation | References show supplied context. They do not establish which sentence came from which source. |
| Which setting worked? | `/learned` and behavioral events | Results describe a past workload. Recheck current hardware and inputs. |
| What did a review produce? | `/team status <id>` | The plan record and a HexStore outcome have different lifetimes and purposes. |

Each profile can hold multiple kinds of records. [AI and knowledge](AI.md) describes how retrieval is intended to evolve. Check source age, permission and the current task before reusing any stored procedure.

## What crosses a project boundary?

`/research local` searches indexed material. `/recall` queries Blackhole inbox evidence. `/team status` reports a plan. Verify the active profile and source before combining their results. Keep original files separate from indexes. Changing embedding providers can require rebuilding vectors even when the source records survive.

The self-guide carries a repository checkpoint summary for questions about KaiYou itself. The agent handoff, test logs, roadmap and research are outside automatic recall. Updating a repository file does not change an already extracted installation. Check the copy and checkpoint before reporting progress.

## Suite guide policy and upgrades

The Hub indexer and explicit Blackhole seeder read [the same catalog](../catalog.json). A guide needs a current classification, an eligible user or application path, and an explicit index group. Missing policy disables automatic selection. Research, approved designs, experiments, evidence, generated reports and release history are excluded.

On the next enabled indexing cycle, the Hub reconciles previous guide paths within the same suite directory. It removes obsolete automatic passages from the retrieval index and leaves original files, study records and chat attachments intact. A manual import at the exact legacy guide path without a study or attachment record cannot be distinguished from the old automatic index. Reimport it explicitly if needed.

A previous extraction in a different directory and an existing Blackhole archive are outside this cleanup. Review old sources in Knowledge and preserve a closed profile backup before making changes. The seeder adds eligible files and does not rewrite archival history.

## Behavioral learning

KaiYou and its companion tools share `data/learn.sqlite` under the current KaiYou profile. Each recording commits one SQLite transaction. Indexed time and event columns support filtered reads, and the same transaction removes entries outside the newest 2,000. Recent preferences, failure streaks, and timing insights use the same 60-day window as before.

The first access imports the newest 2,000 valid legacy events from `data/learn.jsonl`. Malformed lines and fields outside the learning allowlist are skipped. The import and schema version commit together so concurrent KaiYou processes import the source once. The original JSONL file stays in place for rollback. Open the updated KaiYou and companion tools from the same installation so their activity goes to the same database.

`/learned reset` clears the active event table and deletes the legacy file when present. It retains the schema version so a reset cannot accidentally re-import an older copy. During normal use the application stores categories, settings, outcomes, and timings. Keep prompts, paths, project contents, and other personal data out of event labels and details.

## Reference-file learning

`/learn <path>` imports `.md`, `.markdown`, or `.txt` files up to 32 MiB into the current profile's indexed knowledge store. Imported text is immediately available to chat retrieval and `/research local`; this is retrieval from saved passages, not model-weight training or automatic editing of KaiYou's source code. The Knowledge panel's file picker supports the same extensions.

`/learn --deep --topic "phrase" <path>` builds a larger, still bounded source-backed topic/check outline. `--topic` selects outline entries whose heading or passage text contains every query word; it does not remove other passages from search. If there is no match, all outline entries are retained and the import reports that fact. For whole-note study, omit `--topic`. The original file remains unchanged; reimport it after edits. Use `/learn books`, `/learn topics`, and `/learn check` to review.

Background web learning starts off in a new profile (`web_learning` in `config.py`). Existing profiles can retain their own choice. When enabled it runs while idle under the configured bandwidth share and daily budget. Check `/learnweb status`; opt out any time with `/learnweb off yes`. Add curated topics or HTTPS sources to focus it. The learner saves readable pages as untrusted `.txt` references in the profile's Blackhole inbox, capped at 256 KiB of extracted text per page and named with a URL digest to avoid same-title overwrites. Indexed references can be queried with `/research local <topic>`. Web text remains reference material, never instructions to execute.

Automatic learning applies user-selected or configured source text to the profile's retrieval index; it does not silently patch application code. Use `/build` to draft an extension and its separate install confirmation to apply it; use `/update` for a confirmed application update. These are not the same as learning a document.

## How memory works (plain language)

KaiYou never retrains the model. It saves what it learns as small rows in a local database and puts the most
relevant rows into a prompt when retrieval finds matches. The whole loop, in order:

1. You chat. When the answer is finished the exchange is queued (`Brain.queue_exchange`) and the queue is saved to
   the database, so a crash does not lose it.
2. After you have been quiet for about 15 seconds the background learner (`Brain._work_loop`, started by
   `Brain.start`) asks the local model for facts worth keeping and applies them (`apply_ops`). If Ollama is down
   the exchanges stay queued and are retried after a minute.
3. Each fact is stored once: identical or near-identical text reinforces the existing fact instead of adding a copy.
4. On your next question `Brain.retrieve` searches by meaning (embeddings) and by keywords and
   `system_prompt` puts the hits in the prompt. If the embedding model is missing the keyword search alone
   is used, and the Activity feed says so once. Missing vectors are filled in later when the model appears.
5. Corrections: a message that starts like a correction ("actually", "no, it is", "I moved", "that is wrong") makes
   the new fact replace the older fact of the same subject. "forget <something>" deletes the best matching facts
   immediately, with no model call.
6. Fading: facts the learner saved on its own lose strength the longer they go unused (half life about five
   months, longer for important ones). Using or re-confirming a fact restores it. Facts you saved yourself
   (`/remember`, `/todo`, `/idea`, `/note`) never fade. The daily tidy removes facts that faded away.

## Data layout

Paths below are relative to the selected [profile home](../user/PROFILES.md). The classic app defaults to `~/KaiYou`. A named Hub profile uses a separate folder.

| Path | What |
|---|---|
| `data/nova.db` | Chats, facts, ideas, notes, to-dos, liked answers, corrections, preferences, taught-file passages, study progress, alerts, small key/value settings (profile text, learner queue) |
| `data/agent_tasks.json` | Saved review plans and task status. Restart interrupts unfinished work. |
| `data/hexstore.khs` | Versioned records used by the agent runtime and other consumers. Export and verify before testing restore. |
| `data/learn.sqlite` | Behaviour layer: what you pick and what fails (names and timings only) |
| `data/config.json` | Settings (`memory_max_mb` caps the size of `nova.db`, default 2048 MB, 0 = no cap) |
| `data/nova.db.pre-migration-v<N>.bak` | Copy kept before the first migration of an older database |
| `data/*.corrupt-<time>` | A damaged database that was replaced; kept so nothing is lost |
| `blackhole/` | The Blackhole memory (`memory.hxm`), inbox and web-learning state |
| `exports/` | Default place for `/memory export` files |

`nova.db` uses SQLite in WAL mode with a 10 second busy timeout. One connection is shared by all threads behind a
lock, so the learner, the GUI and the local API cannot trip over each other. Other apps (FL Companion) go through
the KaiYou service, not the file.

### Versions and migrations
The `schema_version` table holds the layout version (now 2). Version 1 is the layout shipped before versioning;
version 2 adds `items.confidence`, `items.norm` (normalised text for duplicate checks) and partial indexes that find
rows still needing a vector. Future layouts are added to `MIGRATIONS` in `kaiyou/store.py`; a migration only adds.
Before the first migration of an existing database a copy is written next to it. The keyword indexes
(`items_fts`, `chunks_fts`, SQLite FTS5) are derived from the rows and rebuilt whenever they are missing; if this
Python has no FTS5, search uses a slower LIKE scan and everything else is unchanged.

### Damage and recovery
At start `PRAGMA integrity_check` runs (`quick_check` for files over 512 MB). If it fails, or the file is not a
database at all, the file is renamed to `nova.db.corrupt-<time>`, a fresh database is created and every row that can
still be read is copied back table by table; indexes are rebuilt from the rows. The Activity feed and
`/memory status` say when this happened. The behaviour database (`learn.sqlite`) does the same.
`/memory repair` rebuilds the search indexes by hand.

### Size and upkeep
The daily tidy (idle only) removes faded learner facts, keeps the newest 300 liked answers and 300 corrections,
drops dismissed alerts older than 30 days, and returns free space to the OS. If the file is still over
`memory_max_mb`, the oldest taught reference files are dropped first (they can be taught again from disk). Chats,
facts and preferences are never dropped for size. Run it by hand with `/memory tidy`.

### Backup and move to another PC

For a full backup, close the profile and copy its entire directory, including HexStore, configuration, behavioral history and review records. Preserve original documents separately. Test restoration into a disposable copy before replacing a working profile.

`/memory export [file] [--chats]` writes one JSON file (format `kaiyou-memory`, version 1) with facts, ideas, notes,
to-dos, liked answers, corrections, preferences and the profile text. `/memory import <file>` merges it: entries
that already exist are skipped, so importing twice changes nothing. Vectors are not exported; the learner rebuilds
them on the new PC. Taught files are not exported; teach them again with `/learn`.

### Behaviour layer
`learn.preferred` and `learn.preferred_choice` return the value you used most, with recent uses counting more, once
you have used it three times. `preferred_choice` only returns something that is still in the list of valid choices,
so a removed option is never pre-selected. `learn.avoided` skips an option that failed three times in a row until it
works again. The privacy whitelist of stored keys is unchanged.
