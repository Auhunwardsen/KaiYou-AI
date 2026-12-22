# Cross-platform source map
Paths are relative to the project root. * marks files over 300 lines.

## .audit
### .audit/build_map.py (71)
1: import os
2: from pathlib import Path
3: import subprocess
4: import re
22: sources
35: unpacked
### .audit/update_manifest.py (40)
1: import hashlib
2: import os

## .github/workflows
### .github/workflows/ci.yml (210)
82: from kaiyou import evolve

## .
### Compare melody.bat (17)
### Create desktop shortcut.bat (5)
### KaiYou Hub.bat (27)
### Live Command Center.bat (2)
### Project Board.bat (18)
### Project Monitor.bat (18)

## Samples/Extensions
### Samples/Extensions/bartime.py (13)
2: bars

## .
### Verify files.bat (12)

## dev
### dev/Claude Monitor.bat (18)
### dev/Local Monitor.bat (18)
### dev/OpenCode.bat (4)
### dev/agent_scope.py (145)
2: import argparse
3: from fnmatch import fnmatchcase
4: import json
5: from pathlib import Path
6: import subprocess
39: git
43: changes
49: areas
61: review_errors
73: project_brief
94: related_guides
102: report
142: import sys
### dev/ask_local.py (66)
8: import argparse
9: import json
10: import os
11: import re
12: import sys
13: import urllib.request
16: import worker_status  # noqa: E402
21: post
26: code_only
31: main
36: from kaiyou import polite
### dev/check_command_inputs.py (66)
7: import os
8: from pathlib import Path
9: import sys
10: import tempfile
11: from unittest.mock import patch
28: check
29: from kaiyou import capabilities, commands
### dev/claude_log.py (248)
6: import glob
7: import json
8: import os
9: import re
10: import time
11: from datetime import datetime
21: config_dir
25: newest_log
35: _time
42: step_text
63: friendly_model
70: Session
75: __init__
84: read
109: _event
130: _finish
136: _begin
140: _user
170: _asked
175: _assistant
201: status
215: Team
218: __init__
223: read
244: listed
### dev/claude_monitor.py (314*)
7: import json
8: import os
9: import queue
10: import re
11: import sys
12: import threading
13: import time
14: import tkinter as tk
15: import urllib.request
16: from tkinter import ttk
19: import claude_log  # noqa: E402
20: import worker_status as ws  # noqa: E402
30: clock
35: short
40: count
44: loaded_text
57: agent_row
69: local_row
82: Monitor
86: __init__
107: _build
116: label
150: _table
161: _on_screen
171: _dark_title_bar
175: import ctypes
185: _pin
189: _read_loop
197: collect
209: can_stop
213: draw
241: _took
244: _pick
252: _details
283: _fill
300: stop_local
303: close

## dev/evaluations
### dev/evaluations/__init__.py (1)
### dev/evaluations/answer_eval.py (185)
7: import json
8: import logging
9: import os
10: from pathlib import Path
11: import re
12: import sys
13: import tempfile
14: import time
39: score
63: run_case
74: observe_stream
114: index_reference
127: emit
131: evaluate
152: main
154: from kaiyou.service import KaiYouService
### dev/evaluations/measure_compute.py (107)
8: import json
9: import os
10: import sys
11: import tempfile
12: import time
19: from kaiyou import hexstore, slices, video_plan, virtual_compute   # noqa: E402
20: from kaiyou.compute_fabric import Atom, Fabric                     # noqa: E402
23: measure_memo
27: work
42: measure_derived
55: measure_peak_load
64: measure_resume
68: render_frame
89: main

## dev/evaluations/noca
### dev/evaluations/noca/fixture.py (83)
3: import argparse
4: from pathlib import Path
5: import sys
20: render_cases
31: show
32: import tkinter as tk
33: from tkinter import font, ttk
62: main
73: from kaiyou.ui.transcript import render_md

## dev/evaluations/raster
### dev/evaluations/raster/benchmark.py (220)
3: import argparse
4: import ctypes
5: import itertools
6: import math
7: from pathlib import Path
8: import statistics
9: import sys
10: import time
11: import tracemalloc
13: import numpy as np
16: from kaiyou import skins
22: load_native
39: native_winners
59: numpy_winners
91: projected_geometry
116: grid
134: flat_and_thin_mesh
152: depth_ties
161: peak_mib
170: main
179: run_native
### dev/evaluations/raster/raster.rs (150)
5: fn panic(_info: &core::panic::PanicInfo) -> ! {
7: fn abort() -> !;
18: struct Winner {
24: fn ceil_to_int(value: f64) -> i64 {
29: fn floor_to_int(value: f64) -> i64 {
34: fn fragments<F: FnMut(usize, usize, f32, [f32; 3])>(

## dev/evaluations
### dev/evaluations/test_answer_eval.py (64)
1: from types import SimpleNamespace
3: import pytest
5: from .answer_eval import run_case, score
24: test_answer_check
29: test_tool_refusal_requires_the_requested_tool_call
38: test_service_events_require_a_successful_model_stream
39: chat_stream
46: chat

## dev
### dev/feature_map.py (106)
2: from collections import defaultdict
3: import inspect
4: import json
5: import os
6: from pathlib import Path
7: import re
8: import sys
9: import tempfile
16: conflicts
22: test_references
31: build
32: from kaiyou import agent_tools, capabilities, commands, gui
33: import module_map
70: fn = commands.REGISTRY[name].get("fn")
72: fn = gui.KaiYouWindow.send
74: fn = getattr(commands._load(cap.module), "run", None)

## dev/git_workflow
### dev/git_workflow/test_work_pr.py (257)
3: import json
4: import subprocess
6: import pytest
8: import work_pr
18: Commands
33: __init__
40: __call__
116: draft
127: commands
133: test_preview_is_offline_and_explains_the_draft
157: test_publish_preflight_failure_writes_nothing
164: test_publish_creates_same_repo_draft_despite_same_named_fork_branch
174: test_publish_reuses_existing_draft
183: test_publish_stops_before_push_when_another_pr_already_uses_the_branch
193: test_publish_reuses_a_draft_created_concurrently
200: test_publish_fetches_missing_main_before_comparison
206: test_publish_stops_if_live_main_is_missing_after_fetch
214: test_squash_equivalent_tree_never_opens_a_redundant_draft
232: test_publish_does_not_report_success_for_a_changed_draft
243: test_publish_stops_before_push_when_head_repository_is_unknown
250: test_publish_reports_malformed_creation_response_after_push
### dev/git_workflow/work_pr.py (222)
3: import argparse
4: import json
5: import re
6: import subprocess
7: import sys
8: from urllib.parse import quote
23: WorkflowError
27: run
40: git
44: github
55: github_pages
62: validate_origin
69: draft_url
78: open_draft
114: require_draft
123: protected
133: workflow
208: main

## dev
### dev/handoff.py (149)
10: import argparse
11: import json
12: import os
13: import re
14: import subprocess
15: import sys
16: import time
20: import claude_log  # noqa: E402
21: import work_log  # noqa: E402
22: import worker_status as ws  # noqa: E402
30: short
35: git
44: tree_lines
62: claude_lines
80: small_todo
91: next_lines
110: render
128: save
137: note
### dev/load_guard.py (56)
5: import shutil
6: import subprocess
7: import sys
8: import time
15: graphics
30: measure
32: import psutil
39: Guard
42: __init__
47: check
### dev/local_monitor.py (246)
8: import json
9: import ntpath
10: import os
11: import pathlib
12: import sqlite3
13: import subprocess
14: import sys
15: import time
16: import tkinter as tk
19: import claude_monitor as cm  # noqa: E402
20: import handoff  # noqa: E402
21: import work_log  # noqa: E402
22: import worker_status as ws  # noqa: E402
35: load
43: step
58: agents
96: task_row
117: LocalMonitor
121: _build
146: _clear_hint
151: say
154: busy
157: start_task
166: start
182: take_over
186: draw
194: chat
201: show_change
208: collect
223: can_stop
226: open_log
231: open_handoff
236: _open
### dev/local_worker.py (162)
18: import argparse
19: import difflib
20: import functools
21: import json
22: import os
23: import shutil
24: import subprocess
25: import sys
26: import tempfile
27: import time
29: import worker_status
34: parse_file
39: run_checks
41: from kaiyou import selfrepair
67: diff
77: main
98: from kaiyou import selfrepair
99: from kaiyou.config import Config
100: from kaiyou.llm import LLM
109: stop_check
### dev/module_map.py (163)
6: import ast
7: import collections
8: import json
9: import pathlib
10: import sys
17: sources
26: module_name
33: imports
37: visit
63: _Shape
66: __init__
69: visit_Name
72: visit_arg
76: shape
84: cycles
88: walk
115: build
143: main
### dev/run_assignments.py (351*)
13: import argparse
14: import json
15: import os
16: import queue
17: import re
18: import shutil
19: import subprocess
20: import sys
21: import threading
22: import time
23: import urllib.request
27: import handoff  # noqa: E402
28: import load_guard  # noqa: E402
29: import local_worker  # noqa: E402
30: import work_log  # noqa: E402
31: import worker_status  # noqa: E402
32: from kaiyou import polite, selfrepair  # noqa: E402
41: opencode
53: limit_text
57: may_change
62: git
67: changed
71: removed_test_lines
82: step_words
94: ask
132: work
176: review
185: describe
196: pick_tasks
210: sum_up
220: keep_or_undo
237: do_task
266: take_over
279: run_all
320: main
### dev/test_board_refresh.js (38)
2: const assert = require("node:assert/strict");
3: const fs = require("node:fs");
4: const vm = require("node:vm");
5: const path = require("node:path");
6: const elements = new Map();
7: const element = () => ({
11: const document = {
19: const window = { clearTimeout() {}, setTimeout(fn) { retry = fn; } };
20: const source = fs.readFileSync(path.join(__dirname, "../project-board/board.js"), "utf8");
21: const context = vm.createContext({
35: const rendered = attempts;
### dev/test_claude_monitor.py (204)
2: import json
3: import os
4: import sys
5: import time
7: import pytest
10: import claude_log as cl  # noqa: E402
11: import worker_status as ws  # noqa: E402
14: at
18: said
24: call
28: result
33: ask
37: add
42: test_turn_steps_tokens_and_background
68: test_half_written_damaged_and_unknown_lines
81: test_interrupted_turn_and_step_names
90: test_friendly_model
97: make_agent
105: test_team_lists_helpers
121: test_newest_log
131: test_worker_run_lifecycle
146: test_worker_history_is_capped
155: test_window
157: import claude_monitor as cm
195: test_messages_sent_while_working_count_as_requests
### dev/test_local_monitor.py (130)
1: import json
2: import os
3: import sqlite3
4: import sys
5: import time
7: import pytest
10: import handoff  # noqa: E402
11: import local_monitor as lm  # noqa: E402
12: import work_log  # noqa: E402
13: import worker_status as ws  # noqa: E402
16: store
42: test_agents
52: test_work_log
67: test_window
107: test_handoff_tracks_branch_upstream
117: test_live_handoff
### dev/test_module_map.py (63)
1: import ast
2: import os
3: import sys
6: import module_map as mm  # noqa: E402
9: test_imports_and_load_time
17: test_copies_ignore_variable_names_but_not_calls
18: key
25: test_cycles
30: test_source_map_from_unpacked_handoff
31: import subprocess
32: from pathlib import Path
41: test_git_map_excludes_retired_sources
42: import subprocess
43: from pathlib import Path
57: test_only_intentional_command_sharing_is_allowed
58: from feature_map import conflicts
### dev/test_run_assignments.py (183)
1: import json
2: import os
3: import re
4: import subprocess
5: import sys
7: import pytest
11: import run_assignments as r  # noqa: E402
14: event
18: test_step_words
25: test_assignments_are_well_formed
36: test_settings_stay_local
39: use = [p for p in cfg["policies"] if p["action"] == "provider.use"]
46: test_only_the_lead_starts_helpers
55: test_removed_test_lines
62: test_may_change
71: test_manager_picks_only_listed_items
82: tree
100: outcome
101: work
111: test_pass_is_committed_and_failure_is_undone_but_kept
122: test_stop_between_tasks_is_kept
128: test_crash_undoes_and_records_without_starting_agents
131: crash
139: test_agent_is_killed_after_an_error
143: popen
147: Run
150: beat
159: test_only_one_runner
168: test_high_load_lowers_the_limit
172: after
### dev/test_validate_repo.py (183)
2: import json
3: import pytest
4: import validate_repo as check
7: test_task_identity_and_queue
18: test_catalog_rejects_duplicate_keys_and_unsafe_indexing
29: test_orphans_missing_targets_and_anchors
40: test_near_and_exact_duplicates
47: test_package_must_include_guides_and_exclude_private_reports
57: test_completed_queue
64: test_bug_lifecycle_and_public_summary
84: test_checkpoint_needs_task_and_human_update
94: test_sync_both_views
97: read
111: test_scope_routes_changes_and_requires_review_per_area
124: test_scope_growth_and_derived_files
142: test_scope_points_to_maintained_guide
149: test_startup_reads_current_authorities
150: read
161: test_review_guides_match_runtime_plan_limit
162: import re
163: from kaiyou.agent_runtime.validation import MAX_TASKS_PER_PLAN
171: test_guide_edits_suggest_companion_docs_without_triggering_another_review
178: test_documented_web_learning_default
179: from kaiyou.config import DEFAULTS
### dev/update_manifest.py (33)
5: import hashlib
6: import os
7: import subprocess
13: tracked
19: content
24: write
### dev/validate_repo.py (301*)
2: import argparse
3: import agent_scope
4: import ast
5: from collections import defaultdict
6: from difflib import SequenceMatcher
7: import hashlib
8: import json
9: import posixpath
10: from pathlib import Path
11: import re
12: import subprocess
13: import sys
14: from urllib.parse import unquote
18: from kaiyou import guide_catalog  # noqa: E402
31: unique
40: ledger_errors
75: catalog_errors
94: link_errors
118: duplicate_errors
139: package_errors
159: summary
180: progress_errors
182: records
194: tracking_errors
216: old
222: check
225: read
### dev/work_log.py (118)
8: import argparse
9: import json
10: import os
11: import sys
12: import time
16: import worker_status as ws  # noqa: E402
24: tasks
30: add_task
36: _add_task
48: cell
52: when
56: render
84: save
92: add
103: main
### dev/worker_status.py (132)
5: import contextlib
6: import json
7: import os
8: import threading
9: import time
16: _path
20: read
29: write
45: locked
54: import msvcrt
57: import fcntl
74: stop_requested
78: clear_stop
85: request_stop
89: Run
92: __init__
100: update
104: beat
108: finish
127: current

## fl-companion
### fl-companion/Open FL Companion.bat (7)
### fl-companion/commands.py (398*)
10: import glob
11: import importlib.util
12: import json
13: import os
14: import random
15: import re
16: import shlex
17: import urllib.request
18: from datetime import datetime
20: import fl_help
21: import music_engine as me
22: import synth
23: from local_files import new_export_folder, write_export
45: _safe
49: _parse_note
64: parse_common
84: export_dir
91: build_beat
147: import render
176: render_current
178: import render
198: build_pack
221: make_sound
239: ideas_file
243: save_idea
248: list_ideas
260: ask_kaiyou
267: kaiyou_context
278: load_plugins
302: import music_engine as me
305: countoff
310: relmajor
358: help_text
373: all_command_names
386: plugin_command
390: fl_answer
### fl-companion/companion.pyw (1503*)
8: import array
9: import json
10: import math
11: import queue
12: import os
13: import random
14: import subprocess
15: import sys
16: import threading
17: import time
18: import tkinter as tk
19: from datetime import datetime
20: from pathlib import Path
21: from tkinter import ttk
24: import music_engine as me  # noqa: E402
25: import synth  # noqa: E402
26: import commands as cmds  # noqa: E402
27: import desktop  # noqa: E402
28: import icons as ui_icons  # noqa: E402
29: from local_files import replace_text, write_export  # noqa: E402
32: import winsound  # Windows only, part of stdlib
61: fs
66: scoped_export_dir
77: apply_prefs
88: load_settings
112: save_settings
116: open_folder
131: _render
169: import struct
174: play_events
177: worker
187: stop_audio
193: Companion
194: __init__
203: from tkinter import font as tkfont
289: wait_for_parent
299: import winstyle  # dark, color-matched Windows 11 title bar
304: _restore_placement
334: _maximize
343: _remember_placement
356: _focus_command
360: _shortcut_settings
364: _build_menu
380: _open_command_palette
400: update
412: choose
421: focus_results
436: _style
474: _action
489: _label
496: _text
503: _set_text
508: _say
511: _key
514: _bpm
520: _export
525: from suite_events import record_midi
535: _tab_chords
574: _show_diatonic
584: _gen_chords
591: _chord_events
596: _play_chords
605: _export_chords
612: _tab_melody
637: _gen_melody
648: _draw_roll
681: _play_melody
687: _export_melody
693: _tab_drums
730: _gen_drums
735: _draw_drums
761: _drum_click
774: _drum_key
791: _change_drum_step
800: _play_drums
807: _export_drums
813: _tab_tools
828: _tap
839: _use_tap
844: _refresh_tools
864: _tab_session
900: _notes_path
904: _switch_notes
920: _save_notes
936: _autosave_notes
940: _idea
944: _tab_assistant
969: _state
977: _out
983: _out_path
991: _finish_console_line
1002: _open_link
1009: _bg
1011: runner
1019: _progress
1022: _poll_q
1027: fn = self._q.get_nowait()
1039: _submit_cmd
1048: _history
1055: _complete_cmd
1069: run_command
1090: done
1113: done
1162: done
1173: import samples as smp
1197: import samples as smp
1215: import fl_help
1283: _ask_anything
1299: work
1302: done
1311: _play_buf
1314: worker
1323: _tab_sounds
1359: _gen_sound
1369: work
1373: done
1382: _draw_wave
1396: _save_sound
1406: open_settings
1416: row
1439: browse
1440: from tkinter import filedialog
1448: save
1452: from tkinter import messagebox
1471: _toggle_top
1474: _tick
1480: _close
### fl-companion/desktop.py (68)
2: import re
3: import sys
4: from pathlib import Path
10: from kaiyou.uikit import accel, bind_context, label, pack_buttons
11: from kaiyou.winplace import clamp_geometry, dpi_aware, monitor_work_areas, parse_geometry, ui_scale
14: accel
20: label
24: bind_context
30: pack_buttons
35: parse_geometry
41: monitor_work_areas
44: clamp_geometry
59: dpi_aware
62: import ctypes
67: ui_scale
### fl-companion/fl_help.py (147)
5: import re
99: _tokens
103: search
135: arrangement
### fl-companion/icons.py (123)
7: from __future__ import annotations
9: import json
10: import os
11: import struct
12: import zlib
13: from collections import OrderedDict
14: from weakref import WeakSet
23: _load
38: names
42: has
46: size
53: _rgb
63: mask
72: icon
88: import tkinter as tk
102: app_icon
111: import tkinter as tk
121: clear_cache
### fl-companion/install.bat (55)
### fl-companion/local_files.py (55)
2: import os
3: import tempfile
4: from pathlib import Path
7: replace_text
23: _available_names
31: new_export_folder
40: write_export
### fl-companion/music_engine.py (466*)
7: import random
8: import struct
42: note_name
49: note_freq
53: scale_notes
57: chord_quality
69: diatonic_chord
97: all_diatonic
103: _voice_lead
130: build_progression
149: generate_melody
249: drum_pattern
279: _vlq
288: MidiFile
291: __init__
295: add
300: to_bytes
318: save
324: progression_to_midi
345: melody_to_midi
352: drums_to_midi
374: delay_times
382: camelot
391: relative_key
395: tuning_808
441: arpeggiate
### fl-companion/render.py (103)
8: import array
9: import math
11: import synth
16: _place
25: render_beat
### fl-companion/samples.py (199)
6: import json
7: import math
8: import os
9: import re
10: import struct
11: import time
12: import wave
29: _index_path
33: load_index
41: parse_name
59: scan
94: search
113: stats
123: _read_wav_mono
145: estimate_bpm
173: estimate_key
176: import numpy as np
### fl-companion/suite_events.py (15)
2: import sys
3: from pathlib import Path
6: record_midi
14: from kaiyou import learn
### fl-companion/synth.py (476*)
7: import array
8: import math
9: import os
10: import random
11: import struct
12: import sys
22: midi_to_hz
27: _buf
31: _softclip
38: _onepole_lp
46: _onepole_hp
54: _svf_lp_sweep
70: _normalize
78: _fade_out
85: _trim_silence
92: to_wav_bytes
101: save_wav
109: kick
131: eight08
155: snare
174: clap
198: hat
221: perc
234: rim
248: pluck
273: bell
292: keys
309: _saw_voices
329: pad
345: reese
360: sub_bass
370: lead
384: riser
400: impact
418: vinyl
434: make
### fl-companion/uninstall.bat (8)
### fl-companion/watcher.pyw (87)
7: import json
8: import os
9: import socket
10: import subprocess
11: import sys
12: import time
22: single_instance
32: fl_running
52: close_with_fl
60: main
### fl-companion/winstyle.py (52)
9: import sys
20: _colorref
26: apply
30: import ctypes
31: from ctypes import wintypes
37: setattr_

## kaiyou-app/dev
### kaiyou-app/dev/capture_center.py (36)
2: import os, sys, tempfile, time, tkinter as tk
3: from pathlib import Path
4: from PIL import ImageGrab
5: from unittest.mock import patch
7: from kaiyou import dashboard, learn
### kaiyou-app/dev/check_hub.py (110)
2: import json
3: import os
4: from pathlib import Path
5: import sys
6: import tempfile
7: import time
8: import tkinter as tk
9: from unittest.mock import patch
10: from PIL import ImageGrab
17: from kaiyou import dashboard, learn, polite
18: from kaiyou.hub import Hub
19: from kaiyou.service import KaiYouService
20: from kaiyou.guide_index import GuideWorkers
21: from dev.report import report
28: pump
35: shot
107: import logging
### kaiyou-app/dev/check_storage.py (47)
2: import os
3: from pathlib import Path
4: import sqlite3
5: import sys
6: from contextlib import closing
10: import autonomous
11: import hexbin
14: inspect
### kaiyou-app/dev/compare_melody.py (42)
2: from pathlib import Path
3: import sys
4: import mido
9: notes
26: check
### kaiyou-app/dev/cycles_check.py (43)
2: from pathlib import Path
3: import sys
4: import runpy
5: import bpy
### kaiyou-app/dev/make_icons.py (390*)
8: import json
9: import math
10: import struct
11: import sys
12: import zlib
14: import cairocffi as cairo
20: rrect
29: line
35: circle
41: i_chat
48: i_dashboard
54: i_editor
59: i_music
66: i_craft
72: i_skins
80: i_create
81: spark
92: i_cube
98: i_doctor
103: i_optimize
109: i_clean
115: i_sort
121: i_absorb
126: i_research
131: i_undo
138: i_settings
145: i_menu
150: i_attach
156: i_send
161: i_stop
165: i_up
169: i_down
173: i_save
177: i_alert
182: i_timer
188: i_check
192: i_box
196: i_boxcheck
202: i_eye
207: i_lock
212: i_copy
217: i_trash
224: i_play
228: i_pause
232: i_cut
237: i_export
242: i_open
247: i_image
253: i_audio
258: i_web
264: i_target
268: i_plus
272: i_close
276: i_info
280: i_cpu
290: render_mask
306: pack
322: logo
351: write_ico
352: import io
### kaiyou-app/dev/pad_controller.py (45)
2: import bpy
5: finish
16: box
### kaiyou-app/dev/report.py (26)
2: import argparse
3: import json
4: import os
5: import re
6: import tempfile
7: from pathlib import Path
10: report

## kaiyou-app/kaiyou
### kaiyou-app/kaiyou/__init__.py (17)
6: _adopt_old_environment
12: _startup
13: import os
### kaiyou-app/kaiyou/absorb.py (645*)
16: import os
17: import sys
18: import threading
19: import time
21: from kaiyou import config
22: from kaiyou.replies import reply as _r
41: _engine
44: import blackhole  # the user's engine (bare module names by design)
55: ensure_zip_index
77: _install_extensions
80: import hashlib
81: from pathlib import Path
82: import autonomous
83: import genesis
85: FixedMemory
86: __init__
90: absorb
119: root
123: inbox
127: _open
132: cycle
136: import json
137: import subprocess
138: import tempfile
139: from kaiyou import owned, polite
191: _drop_scratch
193: import re
194: import shutil
204: _cycle_inproc
206: from kaiyou import polite
241: _memory
243: import autonomous
247: analyze_zip_media
251: import tempfile
291: import bpy
317: _png_size
318: import struct
326: blender_trials
330: import subprocess
331: import tempfile
371: best_blender_recipe
378: import json
386: tidy_plan
389: import hashlib
416: tidy
417: import hashlib
418: import tempfile
419: from kaiyou import journal
462: restore_file
487: _media_text
489: import json as _json
512: _summarize
545: run
586: import genesis  # noqa: F401  (engine module)
600: from kaiyou import polite
626: on_idle
### kaiyou-app/kaiyou/activity_panel.py (59)
2: import time
5: ActivityPanelMixin
8: refresh_activity
20: fn = getattr(self.svc, "activity", None)
29: _activity_done
38: _act_note
45: _fill_activity

## kaiyou-app/kaiyou/agent_runtime
### kaiyou-app/kaiyou/agent_runtime/__init__.py (58)
7: from .contracts import (
19: from .engine import AgentSupervisor
20: from .gateway import CapabilityBlocked, ReadOnlyGateway
21: from .llm_executor import LLMAgentExecutor
22: from .neural import context_refs, recall_recent, recall_task, remember_task, shared_memory
23: from .pool import LocalModelPool
24: from .registry import AgentRoleRegistry
25: from .roles import AgentRole, RoleSpec
26: from .services import current_services
27: from .state import TaskStore
28: from .validation import PlanError, validate_plan
### kaiyou-app/kaiyou/agent_runtime/chat.py (88)
2: from pathlib import Path
3: import threading
4: import uuid
6: from . import AgentPlan, AgentRole, AgentSupervisor, AgentTask, LLMAgentExecutor
7: from . import LocalModelPool, PlanError, ReadOnlyGateway, TaskBudget, TaskStore
15: Team
16: __init__
23: close
29: command
64: _run
### kaiyou-app/kaiyou/agent_runtime/contracts.py (100)
3: from dataclasses import dataclass, field
4: from enum import Enum
6: from .roles import AgentRole
9: ContextKind
18: ContextReference
28: SharedContext
33: TaskBudget
50: TaskStatus
59: TaskOutcome
67: AgentTask
79: AgentPlan
88: AgentResult
97: TaskSnapshot
### kaiyou-app/kaiyou/agent_runtime/engine.py (370*)
7: import threading
8: import time
10: from .contracts import AgentResult, TaskOutcome, TaskSnapshot, TaskStatus
11: from .gateway import CapabilityBlocked, ReadOnlyGateway
12: from .services import RuntimeStop, TaskServices, _bind, _unbind
13: from .state import TERMINAL, TaskStore, result_from_dict
14: from .validation import MAX_TASKS_PER_PLAN, PlanError, _validate_tasks, validate_plan
21: _polite_busy
24: from kaiyou import polite
30: AgentSupervisor
33: __init__
53: submit
76: latest_plan
80: _check_capacity
85: cancel
102: snapshot
109: describe
116: add_task
140: wait
153: shutdown
166: _busy_reason
178: _note_waiting
186: _ensure_thread
191: _loop
206: from kaiyou import slices as _slices
220: _queued_locked
223: _ready_locked
248: _reap_locked
277: _start_locked
285: _work
308: _finish_locked
311: from kaiyou import slices as _slices
322: from . import neural
330: _cancel_tree_locked
351: _dependency_results
### kaiyou-app/kaiyou/agent_runtime/gateway.py (56)
7: from collections.abc import Mapping
10: CapabilityBlocked
13: __init__
19: lookup_capability
23: from kaiyou import agent_tools
25: dispatch
26: from kaiyou.capabilities import get_registry
38: readonly_capability_names
39: from kaiyou import agent_tools
43: ReadOnlyGateway
44: __init__
48: invoke
51: fn = self._lookup(capability)
### kaiyou-app/kaiyou/agent_runtime/llm_executor.py (98)
7: import json
9: from . import services as _svc
10: from .contracts import AgentResult, TaskOutcome
11: from .gateway import CapabilityBlocked
12: from .registry import AgentRoleRegistry
18: _initial_messages
47: LLMAgentExecutor
48: __init__
53: _tools_for
54: from kaiyou import agent_tools
58: execute
62: from kaiyou import agent_tools
### kaiyou-app/kaiyou/agent_runtime/neural.py (117)
22: from __future__ import annotations
24: import json
25: import time
33: shared_memory
38: from kaiyou import hexstore
43: remember_task
59: recall_task
71: recall_recent
88: context_refs
94: from .contracts import ContextKind, ContextReference
### kaiyou-app/kaiyou/agent_runtime/pool.py (64)
8: import contextlib
9: import threading
12: LocalModelPool
13: __init__
25: foreground
42: acquire
56: _release
62: in_use
### kaiyou-app/kaiyou/agent_runtime/ports.py (33)
3: from contextlib import AbstractContextManager
4: from typing import Mapping, Protocol, TypeVar
6: from .contracts import AgentResult, AgentTask, SharedContext
7: from .roles import AgentRole
10: AgentExecutor
11: execute
19: SharedModelPool
20: acquire
25: CapabilityGateway
26: invoke
### kaiyou-app/kaiyou/agent_runtime/registry.py (18)
3: from .roles import DEFAULT_ROLE_SPECS, AgentRole, RoleSpec
6: AgentRoleRegistry
7: __init__
14: get
17: list
### kaiyou-app/kaiyou/agent_runtime/roles.py (35)
3: from dataclasses import dataclass
4: from enum import Enum
7: AgentRole
20: RoleSpec
### kaiyou-app/kaiyou/agent_runtime/services.py (167)
8: import json
9: import threading
10: import time
12: from .contracts import TaskStatus
13: from .gateway import CapabilityBlocked
21: RuntimeStop
25: __init__
30: TaskCancelled
34: TaskTimeout
38: BudgetExceeded
42: LoopDetected
46: TaskBlocked
50: current_services
55: _bind
59: _unbind
63: _estimate_tokens
70: TaskServices
71: __init__
85: check_cancel
91: check
115: _count
122: chat
138: call_capability
154: dependency_results
158: spawn_child
160: import dataclasses
### kaiyou-app/kaiyou/agent_runtime/state.py (174)
7: import json
8: import os
9: import threading
10: import time
12: from .contracts import AgentResult, ContextKind, ContextReference, TaskOutcome, TaskStatus
21: default_path
22: from kaiyou import config
28: result_to_dict
37: result_from_dict
47: TaskStore
50: __init__
61: _load
92: _flush
111: add_plan
117: add_task
137: set_status
151: flush
155: _prune
166: record
171: plan_task_ids
### kaiyou-app/kaiyou/agent_runtime/supervisor.py (19)
3: from typing import Protocol
5: from .contracts import AgentPlan, TaskSnapshot
8: RuntimeSupervisor
9: submit
13: cancel
17: snapshot
### kaiyou-app/kaiyou/agent_runtime/validation.py (234)
8: import dataclasses
9: import re
11: from .contracts import AgentPlan, AgentTask, TaskBudget
12: from .roles import AgentRole
28: PlanError
31: __init__
36: normalize_objective
40: _check_budget_values
60: resolve_plan_budget
67: inherit_budget
82: ancestry
94: _find_cycle
122: validate_plan
149: _validate_tasks
218: resolve

## kaiyou-app/kaiyou
### kaiyou-app/kaiyou/agent_tools.py (242)
7: import json
8: import time
10: from .llm import Cancelled
43: _fn
71: tool_schemas
76: tool_names
81: wrap_result
90: _items_text
97: _search_memory
105: _search_knowledge
115: _list_todos
120: _hardware_summary
121: from . import hwprofile
125: _current_time
147: check_command
183: _run_readonly_command
188: from . import commands
203: valid_arguments
212: parse_call
214: fn = call.get("function") if isinstance(call, dict) else None
228: run_tool
230: fn = TOOLS.get(name) if isinstance(name, str) else None
### kaiyou-app/kaiyou/app.py (86)
6: import json
7: import logging
8: import os
9: import sys
10: import urllib.request
16: _call
23: _message
29: import ctypes
35: main
40: from .config import Config
52: from .service import KaiYouService
53: from .server import start_api_server
62: from .gui import KaiYouWindow
### kaiyou-app/kaiyou/approvals.py (196)
18: import json
19: import re
20: import os
21: import threading
22: import time
34: _path
35: from . import config
39: _load
48: _save
57: approve
70: revoke
86: allow_once
91: approved
106: pending
115: confirm_prompt
126: asks_yes
131: listing
146: clear_expired
159: run
### kaiyou-app/kaiyou/bandwidth.py (156)
2: from collections import deque
3: import os
4: import ssl
5: import threading
6: import time
7: from urllib.error import URLError
8: from kaiyou import config, polite
15: gaming
23: import ctypes
24: import psutil
37: policy
45: measured
53: Paused
57: _web_transport
64: from urllib import request, parse
66: import certifi
73: Transport
74: open
82: live_learner
83: LiveLearner
85: __init__
93: rate
109: rate
112: Response
113: __init__
117: __enter__
120: __exit__
123: read
130: Meter
131: open
150: from kaiyou import explorer
### kaiyou-app/kaiyou/brain.py (1325*)
9: import json
10: import logging
11: import os
12: import re
13: import threading
14: import time
15: import unicodedata
16: from array import array
17: from collections import OrderedDict, deque
19: from . import agent_tools, manifest, preferences, readers
20: from .llm import Cancelled, OllamaError, ToolCalls
21: from .store import jaccard, tokens, trust_level, trust_rank
70: _clip
75: _now_str
91: read_file_text
111: chunk_text
139: Brain
140: __init__
169: start
182: shutdown
188: learning
192: _begin
197: _end
202: _idle_for
207: _prefix
213: embed_docs
224: _embed_failed
232: embed_query
250: check_embed_model
272: add_item
294: _find_duplicate
308: update_item_text
315: search_items
326: search_knowledge
334: retrieve
359: _rank_chunks
372: personal_question
376: system_prompt
382: from . import inner_prompt
432: history
447: _file_sources
460: answer_sources
470: _record_answer_sources
478: build_messages
486: from . import brief
506: respond
510: from . import brief
558: _explorer
561: from . import explorer
566: _stream_answer
606: _plain_answer
615: _model_name
622: _tools_unsupported
626: offline_answer
660: ask
691: feedback
716: queue_size
720: queue_exchange
737: forget_request
754: _save_queue
761: _load_queue
768: log_activity
778: working_on
785: waiting_for
789: _work_loop
790: from . import polite
830: _idle_ok
833: from . import polite
846: _idle_llm_ok
855: _every
863: _idle_cycle
882: _idle_rescan
896: consolidate
905: import numpy as np
928: _idle_consolidate
935: _idle_maintain
944: _idle_profile
950: _idle_reflect
976: _idle_inner_prompt
987: from . import inner_prompt
993: _polite_unload
1001: _go
1010: _process_queue
1040: _learn_batch
1060: _parse_ops
1072: apply_ops
1102: _supersede
1115: _maybe_refresh_profile
1124: refresh_profile
1138: summarize_conversation
1162: _reembed_missing
1185: norm_path
1188: _walk
1200: from .markdown_import import EXTENSIONS
1211: learn
1223: _ingest
1239: from .markdown_import import EXTENSIONS, read_passages
1240: from . import web_index
1245: from pathlib import Path
1284: rescan_folders
1289: _rescan_watch_folders
1304: reflect
### kaiyou-app/kaiyou/brief.py (99)
2: from pathlib import Path
3: import json
4: from . import markdown_import
5: from .llm import Cancelled, OllamaError
8: attachment
12: sources
19: passages
42: excerpts
47: read
### kaiyou-app/kaiyou/capabilities.py (242)
14: import re
15: from dataclasses import dataclass
69: Capability
82: cmd
85: as_listing
90: hub_of
94: effect_of
99: from .agent_tools import READONLY_COMMANDS
114: tier_of
119: needs_approval
124: _cap
129: collect
138: add
169: validate
203: Registry
206: __init__
212: get
217: by_hub
220: by_tier
223: tier_of
228: needs_approval
231: __iter__
234: __len__
238: get_registry
240: from . import commands as C
### kaiyou-app/kaiyou/center.py (42)
2: import heapq
3: import json
4: import os
5: import stat
6: import time
7: from pathlib import Path
9: from kaiyou import config
12: reports
### kaiyou-app/kaiyou/cli.py (105)
15: import argparse
16: import json
17: import sys
20: _inputs
30: run
32: from kaiyou.service import KaiYouService
68: main
76: from kaiyou.service import KaiYouService
### kaiyou-app/kaiyou/commands.py (1965*)
13: import ast
14: import difflib
15: import io
16: import importlib
17: import logging
18: import math
19: import os
20: import re
21: import threading
22: import time
24: from . import config, preferences
25: from .llm import Cancelled, OllamaError
26: from .plugins import PluginContext
27: from .store import USER_KINDS
42: Ctx
47: __init__
59: _load
82: _decompiler
89: disabled_modules
98: import json as _json
107: _builtin_commands
132: run_builtin_idle
141: from . import polite
153: fn = getattr(mod, "on_idle", None) if mod else None
160: work
183: _bullets
193: _date
197: _clean_path
201: _learn_options
218: _oneline
222: _cancelled
232: _usage_of
237: from . import capabilities
245: _tier_gate
252: from . import approvals, capabilities
272: command
273: deco
279: list_commands
281: from . import capabilities
290: all_names
294: reserved_names
296: from .capabilities import WINDOW_NAMES
300: parse
311: dispatch
323: from . import evolve
327: from . import learn
334: _dispatch
367: _unknown
371: from . import capabilities, intent
382: _idle_ctx
396: _explorer_svc
409: _run_builtin
418: from . import web_index
462: cmd_sources
467: cmd_help
492: _cap_line
496: _find_by_words
498: from . import capabilities, intent
505: _hub_view
506: from . import capabilities
516: cmd_ask
521: cmd_status
525: parts
534: cmd_system
539: cmd_new
544: cmd_save
556: cmd_alerts
582: cmd_working
596: cmd_teach
614: cmd_preferences
624: cmd_remember
634: cmd_forget
671: cmd_memory
672: from . import memory_io
677: cmd_memories
690: cmd_profile
706: _add
715: _list
723: cmd_idea
728: cmd_ideas
733: cmd_note
738: cmd_notes
742: _open_todos
747: cmd_todo
752: cmd_todos
765: cmd_done
783: cmd_search
800: cmd_learn
801: from . import study, markdown_import
869: cmd_knowledge
902: cmd_reflect
907: cmd_summarize
908: from .brain import read_file_text
946: _delay
960: safe_eval
965: ev
994: cmd_calc
1013: cmd_team
1021: cmd_studio
1023: from . import studio_bridge as SB
1084: cmd_slices
1086: from . import slices as S
1095: _shared
1097: from . import hexstore
1105: cmd_videoplan
1107: from . import video_plan as VP
1148: cmd_work
1150: from . import dispatch as D, virtual_compute as V
1189: cmd_virtual
1191: from . import virtual_compute as V
1236: cmd_fabric
1238: from . import compute_fabric as F
1286: cmd_hw
1288: from . import hardware_layer as HL
1341: cmd_quantum
1343: from . import quantum as Q
1372: cmd_recipe
1374: from . import recipes as R
1407: from . import workplan as W
1418: cmd_ref
1420: from . import references as R
1445: cmd_plan
1447: from . import workplan as W
1501: cmd_workers
1503: from . import workers as W
1511: from . import polite
1546: cmd_brief
1547: from . import brief
1552: cmd_detach
1558: cmd_decompile
1580: work
1627: cmd_tools
1655: cmd_model
1704: _model_setup
1705: from . import model_setup
1758: cmd_prompt
1759: from . import inner_prompt
1814: _unload_bg
1819: _safe
1828: cmd_lite
1841: cmd_unload
1851: cmd_stats
1872: _rss_mb
1875: import psutil
1881: import ctypes
1882: from ctypes import wintypes
1884: PMC
1907: cmd_export
1909: from kaiyou import export_presets
1912: fn = config.path("exports", f"kaiyou_export_{time.strftime('%Y-%m-%d_%H%M%S')}.md")
1940: cmd_plugin
1948: cmd_plugins
1957: from . import evolve as _evolve
1962: from . import selfrepair as _selfrepair
### kaiyou-app/kaiyou/compute_fabric.py (333*)
45: from __future__ import annotations
47: import json
48: import time
49: from dataclasses import dataclass, field
51: from . import hexstore
62: Atom
73: as_dict
79: cost
85: Placement
91: as_dict
96: split
122: _store
126: price
141: remember_price
154: place
160: from . import hardware_layer as HL
178: Fabric
181: __init__
192: plan
203: peak
210: total
214: _hold
221: from . import hardware_layer as HL
226: run
232: from . import hardware_layer as HL
246: from . import slices as _slices
289: _record
300: status
307: describe
314: describe
324: recent
### kaiyou-app/kaiyou/config.py (228)
10: import copy
11: import json
12: import os
13: import threading
14: import time
83: home
88: path
92: ensure_dirs
97: current_module
102: Config
105: __init__
125: get
131: _personality
144: __getitem__
147: as_dict
151: active_model
155: _migrate
174: _apply
206: update
212: set
215: save
### kaiyou-app/kaiyou/craft.py (379*)
15: import json
16: import os
17: import re
18: import shutil
19: import subprocess
20: import sys
21: import time
22: import urllib.request
24: from kaiyou import config, journal, safe_archive
25: from kaiyou.replies import reply as _r
58: _root
64: _state_path
68: _load
76: _save
83: _app
93: _get
99: latest
111: _checksum_for
119: _download
126: find_exe
144: install
219: _self_cmd
224: cli
231: _remove_version
248: current_dir
255: installed
259: open_app
274: run_cli
280: import shlex
290: list_text
301: run
317: gen
362: on_idle
364: from kaiyou import polite
### kaiyou-app/kaiyou/create.py (1068*)
22: import contextlib
23: import gc
24: import json
25: import math
26: import os
27: import random
28: import re
29: import shutil
30: import subprocess
31: import sys
32: import threading
33: import time
35: from kaiyou import config, hwprofile
36: from kaiyou.replies import reply as _r
79: _have
81: import importlib.util
88: output_root
103: slug
109: out_path
122: write_sidecar
131: parse_args
160: _r64
164: parse_size
173: fit_long_side
180: refine_steps
204: _looks_like_named_person
212: check_prompt
227: busy_reason
230: from kaiyou import polite
250: missing_deps
258: deps_message
288: setup_plan
328: _plan_text
344: _installed
346: from importlib.metadata import version
353: _run_step
363: install
365: from kaiyou import journal
392: score_image
394: from PIL import ImageFilter, ImageStat
403: _clip_scores
406: import torch
407: from transformers import CLIPModel, CLIPProcessor
418: pick_draft
433: _torch
434: import torch
438: _infer
448: _bf16_ok
458: Engine
462: __init__
471: signature
476: is_loaded
480: _step_cb
485: cb
490: device
492: import torch_directml
496: dtype
503: _place
525: _speedups
546: _touch
556: unload_if_idle
560: unload
579: image_pipes
592: from diffusers import AutoPipelineForImage2Image, AutoPipelineForText2Image
598: from diffusers.quantizers import PipelineQuantizationConfig
612: from diffusers import AutoencoderTiny
618: _embeds
645: _activate
650: _decode
662: _safety
669: import numpy as np
677: t2i
704: decode_full
713: i2i
732: get_engine
736: from kaiyou import genclient
745: _free_llm
751: from kaiyou import llm
763: current_profile
772: plan_image
799: draft_then_refine
842: _engine_notes
850: _finish_image
851: from PIL import Image
883: _versions
888: _text_only
890: from kaiyou import genclient, vramwatch
903: cmd_image
924: from kaiyou import jobs
929: _pick
937: from PIL import Image
940: from kaiyou import jobs
955: cmd_create
964: from kaiyou import genclient
983: _settings
1022: cmd_hardware
1028: run
1031: import importlib
1037: fn = {"image": cmd_image, "create": cmd_create, "hardware": cmd_hardware}.get(name)
1045: startup_check
1057: on_idle
### kaiyou-app/kaiyou/daily.py (293)
6: import glob
7: import json
8: import os
9: import re
10: import sqlite3
11: import subprocess
12: import sys
13: import time
14: from datetime import datetime, timedelta
17: from kaiyou import config
18: from kaiyou.replies import reply as _r
21: _data
37: _jload
45: _jsave
54: parse_when
82: remind
110: due_reminders
122: _find_fl
130: _launch
155: go
169: import shlex
185: _todos
198: _fmt_min
203: _screen_time_line
210: from kaiyou import powertools as pt  # friendly app names + the tracker's unsaved minutes
243: today
264: from kaiyou import journal
276: on_idle
283: run
### kaiyou-app/kaiyou/dashboard.py (987*)
9: import os
10: import queue
11: import subprocess
12: import sys
13: import threading
14: import time
15: import tkinter as tk
16: from collections import Counter
17: from tkinter import filedialog, font, ttk
19: from kaiyou import absorb, polite, skeletons, webmind
20: from kaiyou import config, center, learn, theme, winplace, winstyle
21: from kaiyou.studio_panel import StudioPanel
27: _read_worker_reports
42: _ago
55: _saved_web_pages
60: _web_status
79: LearningDashboard
83: show
92: __init__
111: px
114: _style_titlebar
122: _style
152: _label
156: _card
163: _btn
175: _toast
183: _table
190: scroll
200: _build
249: select
397: _detail
405: _show_text
416: _clear_search
422: _search
430: work
443: _open_study
450: _choose_markdown
466: work
468: from kaiyou.markdown_import import import_notes
476: _update_import_controls
485: _job
491: work
499: _learn_now
500: from kaiyou import web_index
507: start_focus
516: stop_focus
520: toggle_web
525: set_share
537: open_inbox
549: refresh
554: work
591: _poll
611: import logging
650: _build_tree
652: from kaiyou import worldtree
675: refresh_studio
678: _tree_visible
691: _render
832: close
851: MarkdownStudyPanel
852: __init__
914: button
921: entry
926: show_import_status
935: submit_number
943: submit_page
953: submit_answer
959: submit
967: work
969: from kaiyou.study import run
977: finish
983: display
### kaiyou-app/kaiyou/decompiler.py (3945*)
15: from __future__ import annotations
17: import base64
18: import bz2
19: import datetime as _dt
20: import dis
21: import glob
22: import gzip
23: import hashlib
24: import importlib.util
25: import io
26: import json
27: import lzma
28: import marshal
29: import math
30: import mmap
31: import os
32: import re
33: import shutil
34: import struct
35: import subprocess
36: import sys
37: import tarfile
38: import tempfile
39: import time
40: import zipfile
41: import zlib
44: import numpy as _np  # type: ignore
70: _now
74: _fmt_size
83: _ts
92: _u
96: _cstr
105: _wstr
118: _align
122: _dedup
135: entropy
166: file_hashes
184: extract_strings
229: find_iocs
297: capabilities
317: _caps_md
331: safe_join
354: _Budget
355: __init__
360: allow
369: _write_bytes
376: _which
384: _first_existing
391: _home
395: find_java
411: find_ghidra
438: find_cfr
446: find_7z
455: find_ilspy
462: find_jadx
473: find_pycdc
477: find_r2
509: tool_status
520: run_tool
537: from kaiyou import owned
564: _Ctx
565: __init__
588: open
600: close
610: fact
615: add
619: err
622: out
627: write
638: tool
642: need
648: get_strings
658: _render
716: result
750: pyc_version
762: _magic_for
769: _looks_text
794: detect
892: PEFile
893: __init__
901: parse_headers
935: is_dll
938: rva2off
950: cstr_rva
955: imports
965: _imports_from
1017: exports
1043: resources
1053: name_of
1062: walk
1088: res_data
1095: pdb_path
1111: overlay
1121: parse_version_info
1125: node
1173: _analyze_pe
1424: _sniff_blob
1438: _installer_hint
1470: _try_upx
1491: _child
1513: _native_decompile
1632: parse_dotnet_metadata
1651: S
1696: cwidth
1742: _analyze_dotnet
1830: _pyc_header
1842: pyinstaller_extract
1957: _extract_pyz
1999: _decompile_pycs
2032: _walk_code
2063: _code_summary
2078: _analyze_pyc
2119: _decompile_pycs_single
2140: _jtype
2162: _jflags
2178: parse_class
2213: U
2217: C
2226: members
2255: java_version
2261: class_skeleton
2301: _java_caps
2305: _analyze_class
2323: _java_decompile
2359: _zip_kind
2383: extract_zip
2417: _listing_md
2424: _analyze_zip
2481: _summarize_extracted
2513: _analyze_jar
2576: parse_axml
2587: S
2673: parse_dex
2679: string
2706: _analyze_apk
2778: _caps_from_perms
2793: _analyze_dex
2808: _analyze_elf
2890: _analyze_macho
2937: _fl_text
2951: parse_flp
3074: _analyze_flp
3148: _analyze_wav
3196: _ext80
3204: _analyze_aiff
3227: _analyze_mp3
3283: _analyze_midi
3322: _analyze_flac
3339: _analyze_image
3380: _analyze_media
3397: _analyze_pdf
3428: _analyze_ole
3463: _analyze_lnk
3524: _script_flags
3584: _analyze_text
3615: import ast
3638: _analyze_tar_or_compressed
3711: _comp_name
3716: _analyze_7z
3740: _analyze_asar
3748: walk
3787: _analyze_sqlite
3790: import sqlite3
3811: _analyze_dir
3835: _generic_strings
3860: _dispatch
3880: fn = _ANALYZERS.get(kind)
3900: analyze
### kaiyou-app/kaiyou/diagnostics.py (199)
17: import json
18: import os
19: import re
20: import sys
21: import time
22: import zipfile
32: redact_text
41: redact
60: _version
62: from . import __version__ as v
67: from . import updater
73: _hardware
75: from . import hwprofile
84: _timings
87: from . import learn
94: _errors
96: from . import learn
103: _log_tail
105: from . import config
120: _settings
123: from . import config
132: collect
145: _knowledge
148: from . import hexstore
158: write_bundle
160: from . import config
173: _hardware_md
190: run
### kaiyou-app/kaiyou/diskcache.py (312*)
16: import hashlib
17: import json
18: import os
19: import threading
20: import time
22: from kaiyou import config
29: make_key
33: feed
45: _checksum
49: _safe_area
57: max_bytes_setting
69: _read_cap
78: DiskCache
79: __init__
88: root
91: max_bytes
94: enabled
97: _dir
100: _path
104: get
128: _bad
136: put
144: get_path
159: put_file
169: cp
178: drop
185: _write
208: _entries
235: trim
256: status
264: clear
280: default
290: _mb
294: run
### kaiyou-app/kaiyou/dispatch.py (171)
24: from __future__ import annotations
26: import json
27: import time
29: from . import compute_fabric, hexstore, virtual_compute
35: Chain
38: __init__
46: add
52: instant
55: as_dict
59: __str__
63: work
101: run_atom
133: _record
141: describe
155: recent
### kaiyou-app/kaiyou/editlog.py (307*)
16: import json
17: import os
18: import threading
19: import time
24: _line
28: read_journal
55: Journal
58: __init__
70: _open
82: _ensure_thread
87: _sync_loop
92: append
110: sync
122: compact
143: remove
158: close
183: _sessions_dir
184: from kaiyou import config
188: session_path
189: import hashlib
194: _clean_value
212: replay_editor
226: clamp_state
238: restore_editor
259: EditorSession
262: __init__
270: set
284: _squash
291: finish
295: close
299: sweep_old_sessions
### kaiyou-app/kaiyou/editor.py (846*)
10: import os
11: import queue
12: import shutil
13: import subprocess
14: import sys
15: import tempfile
16: import threading
17: import tkinter as tk
18: from tkinter import filedialog, font as tkfont, ttk
20: from kaiyou import diskcache, editlog, powertools as pt, theme, timebase as tb, uikit, winplace
21: from kaiyou.embedded_tool import mount_frame
33: fmt_t
44: QuickEditor
48: show
59: mount
63: __init__
96: from kaiyou import winstyle
112: _px
115: _trim_shortcut
120: _btn
134: _build
185: _show_log_menu
194: _set_actions
201: from kaiyou import craft
255: open_export
256: from kaiyou import export_presets as ep
265: from kaiyou import winstyle
281: row
293: from kaiyou import learn
324: apply_preset
344: snapshot
367: settings
386: go
399: from kaiyou import learn
407: work
422: pick
429: load
454: work
459: _on_meta
487: _start_session
516: _note
523: _end_session
533: _ff
540: _snap
546: _frame_key
550: _frame_png
569: _render_png
589: _preview_size
594: _frame_async
606: work
614: _strip_async
615: work
629: _wave_async
630: work
635: _draw_strip
649: _strip_click
655: _on_scrub
667: _draft_now
671: _settle_in
676: _settle
685: _scrub_release
689: set_in
694: set_out
699: _update_range
706: run
712: work
725: _say
731: _log_result
734: import re
747: _open_out
758: play
769: _poll
827: _on_destroy
831: _release
843: close
### kaiyou-app/kaiyou/embedded_tool.py (29)
3: import tkinter as tk
6: mount_frame
12: add_bind_tag
23: unbind

## kaiyou-app/kaiyou/engines
### kaiyou-app/kaiyou/engines/__init__.py (0)

## kaiyou-app/kaiyou/engines/blackhole
### kaiyou-app/kaiyou/engines/blackhole/autonomous.py (101)
2: import argparse, hashlib, io, json, os, re, time, zlib, lzma, bz2, subprocess, tempfile, shutil
3: from pathlib import Path
4: from media import Store, CHUNK, TEXT
6: Memory
7: __init__
12: absorb
33: scan
43: recall
45: optimize
58: audit
70: cycle
73: decode_block
82: main
### kaiyou-app/kaiyou/engines/blackhole/blackhole.py (93)
2: import argparse, hashlib, json, math, os, re, sqlite3, subprocess, sys, tempfile, time, zipapp
3: from pathlib import Path
4: from genesis import Genesis, run
9: tokens
10: relevance
12: valid_trial
15: compile_self
28: Blackhole
29: __init__
32: promote
40: analyze
64: recall
69: cycle
81: main
### kaiyou-app/kaiyou/engines/blackhole/codec.py (70)
2: import struct, zlib, bz2, lzma, math
3: from collections import Counter
5: pack
13: unpack
22: encode
43: decode
46: inflate
### kaiyou-app/kaiyou/engines/blackhole/density.py (32)
2: import zlib,lzma,bz2,struct,os
3: from functools import lru_cache
4: import codec
6: base
7: candidates
### kaiyou-app/kaiyou/engines/blackhole/genesis.py (106)
2: import argparse, hashlib, json, os, platform, shutil, sqlite3, subprocess, tempfile, time
3: from pathlib import Path
4: from autonomous import Memory
8: run
11: discover
16: import psutil
36: policy
41: Genesis
42: __init__
46: close
47: learn
57: digest
68: recipe
72: cycle
78: recall
80: encode
89: digest
94: main
### kaiyou-app/kaiyou/engines/blackhole/hexbin.py (212)
2: import bz2, hashlib, struct, zlib, lzma, os, tempfile, re, time, json, urllib.request, urllib.error, argparse
3: from pathlib import Path
4: from codec import encode, decode
5: from density import candidates as extra, base
9: vi
13: readvi
20: field
21: readfield
25: sha
26: delta
29: serialize
54: parse
107: Memory
108: __init__
114: commit
133: remember
143: get
147: recall
155: optimize
156: stats
157: close
158: reserve
163: NoRedirect
164: redirect_request
165: Learner
166: __init__
167: from urllib.parse import urlsplit
174: fetch
197: cycle
### kaiyou-app/kaiyou/engines/blackhole/media.py (122)
2: import argparse, hashlib, io, json, os, re, sqlite3, subprocess, tempfile, zipfile, zlib
3: from pathlib import Path, PurePosixPath
4: from contextlib import closing, contextmanager
9: Store
10: __init__
18: transaction
25: close
26: __enter__
27: __exit__
28: usage
29: add
49: add_file
56: import_zip
67: find
71: annotate
77: restore
101: stats
103: main
### kaiyou-app/kaiyou/engines/blackhole/pilot.py (119)
2: import hashlib, struct, zlib, lzma, ctypes as C, ctypes.util, time, os, tempfile, json, random
3: from pathlib import Path
4: from hexbin import serialize, parse
14: zstd
22: chunks
30: pack
40: unpack
42: u
64: envelope
67: decode
84: tournament
96: apply
112: workloads

## kaiyou-app/kaiyou
### kaiyou-app/kaiyou/evolve.py (813*)
15: import ast
16: import json
17: import os
18: import re
19: import shutil
20: import subprocess
21: import sys
22: import tempfile
23: import threading
24: import time
25: import zipfile
27: from kaiyou import config, journal
42: _usage_path
46: _load_usage
54: _save_usage
62: record_usage
78: record_chat
91: _fmt_ago
98: cmd_usage
109: suggest_keep_alive
119: _tune_plan
137: from kaiyou import commands as C
157: cmd_tune
192: _self_cmd
198: cli
241: _extract_code
246: _slug
251: _sandbox_test
286: build_plugin
288: from kaiyou import plugins as P
289: from kaiyou import commands as C
321: cmd_build
333: from kaiyou import plugins as P
344: cmd_build_install
368: _app_update_status
370: from kaiyou import updater
375: _backup_app
376: from kaiyou import updater
380: cmd_update
381: from kaiyou import updater
396: from kaiyou import craft as _craft
445: _versions_dir
451: snapshot
493: list_versions
497: rollback
523: validate_install
565: cmd_versions
580: cmd_rollback
601: selfcheck
603: from kaiyou import commands as C
699: cmd_selfcheck
708: cmd_build_fix
728: register_more
730: _versions
734: _rollback
738: _selfcheck
743: register
745: _build
756: _tune
760: _update
764: _usage
775: on_idle
792: from kaiyou import learn
798: from kaiyou import updater
### kaiyou-app/kaiyou/explorer.py (898*)
6: use      good pages join the chat index as untrusted web reference; sites that help answers are preferred later,
13: import html
14: import ipaddress
15: import json
16: import os
17: import re
18: import socket
19: import subprocess
20: import sys
21: import tempfile
22: import threading
23: import time
24: import urllib.error
25: import urllib.parse
26: import urllib.request
27: import urllib.robotparser
28: import zlib
29: from html.parser import HTMLParser
31: from kaiyou import bandwidth, config, owned, polite, webmind
32: from kaiyou.replies import reply as _r
71: Stop
76: _path
80: load
93: _save
104: _host
109: _owner
115: _on
130: topic_from
150: _names
153: import getpass
160: want
173: _on_web
177: after_answer
194: bad_answer
209: _next_topic
244: _check_url
254: _Redirects
257: redirect_request
262: _open
263: import ssl
265: import certifi
273: _ledger
277: used_today
288: _reserve
293: _refund
300: _halt
307: _rate
311: get
354: _allowed
374: _document
398: _LinkParser
399: __init__
403: handle_starttag
408: handle_data
412: handle_endtag
418: _links
430: _index
438: search
460: search_videos
467: _site
473: _score
479: choose
505: _terms
511: _about
526: _paragraphs
530: examine
549: shared_points
575: _searches
594: _ask_model
622: _keep
636: _forget
649: _prune
662: _read
664: from kaiyou import powertools
689: _watch
691: from kaiyou import media_text
702: _video_ready
704: from kaiyou import media_text
710: explore
763: _visit
783: _finish
822: _merge
841: on_idle
849: from kaiyou import web_index
855: status_text
876: run
879: from kaiyou import media_text
887: from kaiyou import web_index
896: from kaiyou import readers
### kaiyou-app/kaiyou/export_presets.py (367*)
16: import os
17: import re
18: import subprocess
19: import sys
20: import time
22: from kaiyou import owned
23: from kaiyou import powertools as pt
24: from kaiyou import timebase as tb
69: _fps_value
75: _src_rate
80: trim_args
93: _src_fps
101: youtube_bitrate
108: _slug
112: out_path
122: build
171: from kaiyou import hwenc
229: build_audio
243: _has_encoder
255: _learn_encode
258: from kaiyou import learn
265: run_ffmpeg
305: from kaiyou import hwenc
325: _match_preset
339: run_command
354: gen
362: run
### kaiyou-app/kaiyou/finish_library.py (329*)
2: from dataclasses import dataclass
3: import math
4: from pathlib import Path
5: import random
6: from uuid import uuid4
8: from kaiyou import skins
12: Material
40: _color_ramp
52: _grain
59: _material
72: _field
95: _shards
115: _pattern
137: render_finish
152: apply_preset
197: generator_defaults
203: _shade
207: _hex
211: _hue_cycle
213: import colorsys
225: generate_material
300: apply_generated
### kaiyou-app/kaiyou/firstrun.py (182)
10: import re
12: from . import model_setup
25: run
30: _clean_name
37: _gen
42: Setup
43: __init__
51: needs
55: should_offer
58: wants
66: _hardware
72: from . import hwprofile
81: _finish
86: handle
102: _command
128: _step
158: _model_offer
176: _download
179: gen
### kaiyou-app/kaiyou/genclient.py (501*)
13: import itertools
14: import os
15: import secrets
16: import shutil
17: import subprocess
18: import sys
19: import tempfile
20: import threading
21: import time
23: from kaiyou import config, owned, vramwatch
31: WorkerError
36: WorkerCrashed
40: WorkerHung
44: WorkerOOM
48: JobCancelled
52: exit_text
66: _kind_oom
70: _cancel_requested
72: from kaiyou import jobs
78: _note_progress
80: from kaiyou import jobs
86: WorkerClient
89: __init__
108: alive
111: _env
122: _tail
130: start
131: from multiprocessing.connection import Listener
148: accept
181: _kill
191: _reset
200: _ensure
206: stop
220: request
273: _crashed
294: get_client
303: shutdown
310: worker_mode
319: RemoteEngine
322: __init__
330: _call
340: is_loaded
341: from kaiyou import create
347: t2i
352: decode_full
357: i2i
362: unload
371: GuardedEngine
374: __init__
382: pipes
386: last_used
389: unload
392: take_notes
396: _guarded
438: t2i
441: i2i
444: call
448: from PIL import Image
453: decode_full
460: make_engine
463: from kaiyou import create
469: _PathFrame
470: __init__
473: save
477: FrameList
478: __init__
482: cleanup
486: remote_video_factory
490: run
### kaiyou-app/kaiyou/genworker.py (238)
20: import gc
21: import os
22: import sys
23: import threading
24: import time
25: import traceback
31: GenWorker
32: __init__
42: progress
45: _engine
47: from kaiyou import create
52: _drop_video
58: _empty_caches
69: loaded
76: op_skin_preview
78: from kaiyou.skinstudio import _PreviewRenderer
82: op_ping
85: op_t2i
101: op_decode
109: op_i2i
115: op_unload
122: op_video
124: from kaiyou import videogen
145: from PIL import Image
151: handle
153: from kaiyou import vramwatch
155: fn = getattr(self, "op_" + str(msg.get("op")), None)
176: idle_exit
184: serve
204: connect_from_env
206: from multiprocessing.connection import Client
213: main
214: from . import polite
220: send
### kaiyou-app/kaiyou/gui.py (2776*)
3: from kaiyou.gui import KaiYouWindow
22: from __future__ import annotations
24: from bisect import bisect_right
25: from collections import deque
26: import os
27: import queue
28: import re
29: import sys
30: import threading
31: import time
32: import traceback
33: import webbrowser
35: import tkinter as tk
36: import tkinter.font as tkfont
37: from tkinter import filedialog, ttk
39: from kaiyou import theme, uikit, winplace
40: from kaiyou.activity_panel import ActivityPanelMixin
41: from kaiyou.ui.event_pump import poll_window
42: from kaiyou.ui.transcript import (
76: apply_theme
115: _pick
126: FlatButton
130: make_kinds
138: __init__
153: _paint
156: from kaiyou import icons
164: set_icon
168: set_kind
178: PEntry
181: __init__
192: _in
198: _out
204: value
207: set_value
214: clear
218: _dialog
228: _center
236: from kaiyou import winstyle
242: ask_text
252: get
258: get
264: ok
287: ask_yes
294: ok
314: Msg
317: __init__
327: Transcript
330: __init__
391: _tag
397: _on_resize
405: _layout_welcome
422: width_chars
429: at_bottom
432: scroll_end
435: _write
463: _clicked
464: fn = self.click.get(tag)
469: clear
485: welcome
487: from kaiyou import icons
527: add_user
532: add_sys
535: add_alerts
543: start_assistant
549: render_body
574: add_actions
591: mark_rating
600: KaiYouWindow
601: __init__
653: from kaiyou import icons
711: check_gpu
712: from kaiyou import create
717: from kaiyou import safemode
729: _fonts
736: F
743: _style
768: _build
966: _sidebar_default
969: _sidebar_width
973: _build_splitter
981: paint
984: drag
987: press
992: release
996: step
1000: reset
1017: _build_right_panel
1044: paint
1047: drag
1050: press
1057: release
1061: step
1065: reset
1085: _right_panel_width
1094: _right_panel_min_width
1100: _set_right_panel_width
1109: _apply_right_panel_width
1115: _sync_right_panel_visibility
1133: _set_details
1140: _show_conversation_details
1150: _show_item_details
1163: _item_selected
1166: _set_sidebar_width
1172: _apply_sidebar_width
1177: _set_chat_title
1181: _fit_chat_title
1197: _refit_chat_title
1202: _fit_chat_title_now
1212: _layout_composer
1245: _listbox
1256: _bind_keys
1270: _input_binds
1282: _worker_loop
1294: bg
1299: _task_error
1302: _chat_thread
1313: _poll
1316: _handle
1335: _tk_error
1345: _input_text
1348: _set_input
1354: fill_input
1359: _focus_input
1363: _send_or_stop
1369: send
1445: _on_event
1460: _finish_reply
1483: stop
1494: new_chat
1505: show_welcome
1509: load_conversation
1514: _show_conv
1535: rate
1548: save_note
1552: copy_text
1558: _on_return
1565: _on_tab
1570: _on_arrow
1599: _on_input_change
1605: _autogrow
1618: _update_palette
1644: _hide_palette
1649: open_palette_button
1655: _pal_accept
1676: _set_commands
1686: _escape
1691: toggle_sidebar
1701: toggle_right_panel
1714: _on_root_resize
1739: show_tab
1769: _conv_loading_placeholder
1773: from kaiyou import skeletons
1786: refresh_convs
1794: _list_note
1800: _fill_convs
1818: _sel
1822: _conv_clicked
1834: _conv_menu
1846: _conv_delete
1860: _reload_if
1864: reload_items
1873: _items_failed
1878: _fill_items
1904: _item_hint_text
1908: _cur_item
1914: add_item
1922: edit_item
1932: delete_item
1938: undo
1939: readd
1948: toggle_item
1955: _item_click
1960: _item_menu
1981: refresh_status
1985: _status_tick
1995: _apply_status
2037: show_alerts
2038: fn = getattr(self.svc, "alerts", None)
2043: shown
2055: dismiss_alert
2056: fn = getattr(self.svc, "dismiss_alert", None)
2061: toast
2068: _toast_clear
2073: _toast_click
2080: open_settings
2096: label
2100: entry
2108: box
2131: add_folder
2163: pick_accent
2203: hw_report
2204: from kaiyou import hwenc
2210: from kaiyou import hwprofile
2216: show_hw
2221: save
2243: from kaiyou import learn
2252: done
2273: analyze_file
2278: import_files
2285: from kaiyou import brief, markdown_import
2287: go
2294: parse_duration
2325: _build_rail
2326: from kaiyou import icons
2337: make
2348: _fit_rail
2365: _button_tip
2368: show
2377: _rail_action
2379: from kaiyou import learn
2399: _show_tip
2412: _hide_tip
2420: open_editor
2424: from kaiyou.editor import QuickEditor
2429: open_skins
2433: from kaiyou.skinstudio import SkinStudio
2438: open_dashboard
2442: from kaiyou.dashboard import LearningDashboard
2447: timer_cmd
2497: _fmt_left
2502: _timer_tick
2522: _timer_done
2528: _timer_alert
2531: beep
2533: import winsound
2547: summon
2556: import ctypes
2568: _debounce
2573: rescale
2583: gui_state
2611: close
2614: _host_destroyed
2618: _close
2649: run
2653: _win_extras
2655: from kaiyou import winstyle
2663: _start_hotkey
2668: loop
2670: import ctypes
2671: from ctypes import wintypes
2687: _enable_dnd
2694: import ctypes
2695: from ctypes import wintypes
2715: proc
2745: _win_cleanup
2749: import ctypes
2758: mount_workspace
2771: from kaiyou.service import KaiYouService  # type: ignore
### kaiyou-app/kaiyou/guide_catalog.py (75)
3: import json
4: from pathlib import PurePosixPath
7: _unique
16: _allowed
28: load_catalog
56: reconcile
### kaiyou-app/kaiyou/guide_index.py (206)
3: from collections import deque
4: from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
5: import os
6: from pathlib import Path
7: import threading
8: import time
10: from kaiyou import brain, guide_catalog, learn, owned, polite
20: _index_lease
25: _fingerprint
29: GuideWorkers
30: __init__
42: limit
46: limit
55: parallelism
58: plans
62: set_state
74: reports
79: _pending
115: _index
152: _cycle
186: cycle
193: run
202: close
### kaiyou-app/kaiyou/hardware_layer.py (322*)
39: from __future__ import annotations
41: import json
42: import os
43: import time
44: from dataclasses import dataclass, field
46: from . import hexstore
63: Device
71: __post_init__
78: as_dict
82: __str__
93: Lease
102: held
105: as_dict
109: __str__
114: Route
119: as_dict
125: _real
137: from . import workplan
147: from . import vramwatch
155: limits_for
163: apply_limits
188: env_for
199: Router
206: __init__
209: plan
241: lease
258: release
267: _record
277: recent_routes
298: describe
309: describe_route
315: probe
### kaiyou-app/kaiyou/hexstore.py (471*)
46: from __future__ import annotations
48: import hashlib
49: import itertools
50: import json
51: import os
52: import re
53: import struct
54: import tempfile
55: import threading
56: import time
69: stamp
80: StoreError
84: _sha
88: _pack
101: _unpack
142: _file_signature
146: HexStore
149: __init__
163: _load
191: _refresh_if_changed
201: _write
231: _commit
249: put
281: remove
293: restore
328: get
333: keys
338: records_with_meta
347: search
367: stats
378: verify
393: log
398: export
412: _file_lock
415: __init__
420: __enter__
438: __exit__
450: _data_dir
451: from . import config
457: shared_store
468: forget_cache
### kaiyou-app/kaiyou/hub.py (495*)
2: import json
3: import os
4: from pathlib import Path
5: import subprocess
6: import sys
7: import tkinter as tk
8: from tkinter import ttk
10: from kaiyou import learn, owned, theme, uikit
11: from kaiyou.hub_icons import symbol
12: from kaiyou.guide_index import MAX_JOBS
30: Hub
31: __init__
101: from kaiyou.hub_menu import install
104: focus_navigation
109: open_from_keyboard
114: switch_focus
126: hide_hint
131: hint
146: resize
176: paint
190: apply
247: paint_accent
251: settings
286: workspace_settings
290: save
299: navigate
340: from kaiyou.gui import mount_workspace
347: from kaiyou.editor import QuickEditor
350: from kaiyou.skinstudio import SkinStudio
358: remember_panes
369: save
375: show_jobs
376: from kaiyou.job_panel import JobPanel
384: projects
407: task_detail
414: sync_project
415: from kaiyou import project
443: monitor
462: launch_fl
465: from tkinter import messagebox
480: close
### kaiyou-app/kaiyou/hub_desktop.py (119)
2: import queue
3: import sys
4: import tkinter as tk
5: from pathlib import Path
10: install
18: Windows
19: __init__
20: from kaiyou.gui import KaiYouWindow
35: toggle
50: poll
66: close
67: from kaiyou.gui import KaiYouWindow
75: Tray
76: __init__
77: import ctypes as c
78: from ctypes import wintypes as w
80: IconData
103: add
107: set_tip
112: notify
117: close
### kaiyou-app/kaiyou/hub_icons.py (63)
2: from functools import lru_cache
6: _raster
7: from PIL import Image, ImageDraw
10: stroke
15: box
49: import math
58: symbol
60: from PIL import ImageTk
### kaiyou-app/kaiyou/hub_menu.py (106)
2: import tkinter as tk
3: from tkinter import messagebox
5: from kaiyou import __version__, uikit
8: groups
18: install
22: menu
27: chat
30: item
31: invoke
39: about
43: draft
50: quit_hub
76: generate
91: rebuild
105: from . import hub_desktop
### kaiyou-app/kaiyou/hwenc.py (150)
7: from __future__ import annotations
9: import os
23: preference
31: import json
32: from kaiyou import config
39: works
41: from kaiyou import powertools as pt
57: pick
67: from kaiyou import powertools as pt
75: _avoided
81: from kaiyou import learn
87: available
92: rate_args
125: cpu_fallback
### kaiyou-app/kaiyou/hwprofile.py (734*)
27: import json
28: import os
29: import platform
30: import re
31: import shutil
32: import subprocess
33: import sys
110: _run
118: vendor_from
135: is_integrated
146: _gpu
153: _ignored
159: parse_nvidia_smi
172: parse_wmi_json
198: parse_wmic_csv
216: parse_rocm_smi
237: _win_registry_gpus
239: import winreg
259: val
281: _win_wmi_gpus
292: _linux_gpus
326: _mac_gpus
334: _torch_gpus
348: _ram_bytes
350: import psutil
356: import ctypes
358: MS
374: _cpu
378: import winreg
401: _merge
419: _probe
442: best_gpu
451: detect
460: fingerprint
469: _rocm_windows_ok
476: pick_backend
511: _device_for
515: usable_vram
526: pick_profile
545: _cfg
548: from kaiyou import config
552: settings
557: save_settings
565: coerce
594: get_profile
624: _fits
641: check_hardware_change
691: encoder_hint
695: from kaiyou import hwenc
707: report
### kaiyou-app/kaiyou/icons.py (164)
7: from __future__ import annotations
9: import json
10: import os
11: import struct
12: import zlib
13: from collections import OrderedDict
14: from functools import lru_cache
15: from weakref import WeakSet
40: _stroke_mask
47: covered
62: _load
77: names
81: has
85: size
92: _rgb
102: mask
113: icon
129: import tkinter as tk
143: app_icon
152: import tkinter as tk
162: clear_cache
### kaiyou-app/kaiyou/inference.py (23)
2: from typing import Protocol, runtime_checkable
6: InferenceProvider
9: is_up
10: list_models
11: loaded_models
12: has_model
13: chat
14: chat_stream
16: embed
17: pull
18: unload
19: cancel_all
20: pop_notices
21: close
### kaiyou-app/kaiyou/inner_prompt.py (248)
14: import datetime
15: import json
16: import os
17: import re
18: import threading
20: from . import config
57: path
61: history_dir
65: _split
82: load
101: _write
112: _snapshot
130: save
143: clean_notes
158: history
165: revert
179: render
206: gather_evidence
233: self_revise
### kaiyou-app/kaiyou/intent.py (139)
11: import difflib
12: import math
13: import re
14: from dataclasses import dataclass
15: from functools import lru_cache
36: words
47: _stem
55: Route
62: auto_runnable
68: _index
74: put
94: _score
106: route
136: suggestions
### kaiyou-app/kaiyou/job_panel.py (111)
2: import tkinter as tk
3: from tkinter import messagebox
5: from kaiyou import jobs
8: row
17: JobPanel
18: __init__
49: selected
53: select
65: refresh
86: action
107: close
### kaiyou-app/kaiyou/jobs.py (500*)
21: import json
22: import os
23: import re
24: import threading
25: import time
26: from types import SimpleNamespace
28: from kaiyou import config
29: from kaiyou.replies import reply as _r
43: Job
44: __init__
58: to_dict
64: shown_state
68: JobQueue
69: __init__
82: _load
116: _save
131: _best
137: _ahead
141: _busy
142: fn = self.busy_fn
145: from kaiyou import create
146: fn = create.busy_reason
154: _finish
165: submit_run
169: _run
218: from kaiyou import slices
236: from kaiyou import hardware_layer as HL
242: import psutil
247: from kaiyou import polite
264: from kaiyou import genclient
310: from kaiyou import hardware_layer as HL
316: from kaiyou import genclient
330: _checkpoint
337: _progress
346: get
349: pause
359: resume
368: cancel_job
381: set_priority
391: clear
399: cancel_requested
403: note_progress
408: listing
418: get_queue
427: submit_run
431: cancel_requested
436: note_progress
443: _age
448: table
468: run
### kaiyou-app/kaiyou/journal.py (191)
13: import json
14: import os
15: import shutil
16: import subprocess
17: import sys
18: import threading
19: import time
21: from kaiyou.replies import reply as _r
27: _path
34: _load
42: _save
50: record
60: listing
64: _revert_one
70: import winreg
123: revert
158: run
185: import ctypes
### kaiyou-app/kaiyou/labs.py (2359*)
18: import json
19: import math
20: import os
21: import random
22: import re
23: import shutil
24: import socket
25: import statistics
26: import struct
27: import subprocess
28: import sys
29: import threading
30: import time
31: import urllib.parse
32: import urllib.request
33: import zlib
34: from datetime import date, datetime, timedelta
36: from kaiyou.replies import reply as _r
76: _home
78: from kaiyou import config
84: _dir
90: _confirm
94: _yes
102: _jload
110: _jsave
118: _slug
123: _unique
134: _human
142: _split_paths
163: _open_folder
196: beat_name
203: _norm_key
209: parse_typebeat
242: tag_chars
249: build_tags
290: typebeat
372: parse_cover
393: _font
394: from PIL import ImageFont
407: _wrap
423: _fit_text
439: _cover_pillow
440: from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
445: soft
571: _png_gradient
573: colour
579: chunk
592: png_size
600: cover
612: from PIL import Image
622: from PIL import ImageFilter, ImageEnhance
639: _ffmpeg
644: import imageio_ffmpeg
654: _ff
660: _loudnorm_blocks
671: _f
678: measure
689: _fmt_m
693: _loud_notes
705: loudness
742: master
823: _next_friday
827: release
890: parse_splits
926: splitsheet
961: delaytime
990: _key_event
996: _action
1001: _project_godot
1047: func _ready() -> void:
1051: func _physics_process(delta: float) -> void:
1077: func add_coin() -> void:
1090: func _physics_process(delta: float) -> void:
1096: func add_coin() -> void:
1105: func _ready() -> void:
1109: func _on_body_entered(body: Node2D) -> void:
1126: func _ready() -> void:
1130: func _unhandled_input(event: InputEvent) -> void:
1143: func _physics_process(delta: float) -> void:
1165: _scene_2d
1214: _scene_3d
1249: _find_godot
1255: import glob
1267: game
1345: dns_query_packet
1351: _skip_name
1367: dns_parse
1390: dns_time
1419: _pct
1424: dns_bench
1429: work
1448: _ps
1457: active_dns
1484: _ipv4
1486: import ipaddress
1492: _elevated_ps
1494: import base64
1495: import ctypes
1502: _elevated_undo_cmd
1503: import base64
1509: _dns_restore_script
1516: dns
1542: from kaiyou import journal
1569: pub = {k: v for k, v in ok.items() if not k.startswith("Current")}
1586: shader_dirs
1606: _tree_size
1620: shadercache
1651: from kaiyou import journal
1706: _norm_unit
1714: unit_lookup
1747: _to_k
1751: _from_k
1755: convert
1771: _num
1780: units
1825: _http_get
1833: _initials
1844: _date_parts
1852: format_crossref
1867: apa_name
1894: ieee_name
1922: _Meta
1923: __init__
1927: parse_html_meta
1928: from html.parser import HTMLParser
1931: P
1934: handle_starttag
1943: handle_endtag
1947: handle_data
1958: format_web
1987: cite
2041: _tcp_latency
2055: _download
2059: work
2087: _upload
2092: work
2115: speedtest
2154: _focus_load
2159: _focus_end
2171: focus_stats
2191: focus
2230: _fl_project_dirs
2237: _flp_files
2256: flpbackup
2257: import zipfile
2311: on_idle
2313: from kaiyou import polite
2351: run
2352: fn = _HANDLERS.get((name or "").lstrip("/").lower())
### kaiyou-app/kaiyou/learn.py (379*)
14: from __future__ import annotations
16: import json
17: import logging
18: import math
19: import os
20: import sqlite3
21: import threading
22: import time
23: from collections import Counter, defaultdict, deque
24: from contextlib import suppress
25: from pathlib import Path
27: from kaiyou import config
51: _label
58: _clean
73: _legacy_rows
104: _migrate
113: _backup_before_migration
128: _open_checked
147: close
156: _db
204: note
228: health
233: events
259: preferred
264: _preferred
278: preferred_choice
285: avoided
292: avg_seconds
296: _average
301: insights
306: _insights
347: reset
361: run
### kaiyou-app/kaiyou/learner.py (235)
7: import os
8: from pathlib import Path
9: import subprocess
10: import sys
11: import time
13: from kaiyou import config, owned
19: idle_steps
21: from kaiyou import absorb, explorer, study, web_index, webmind
23: blackhole
35: _file
39: _lease
43: launch
56: ask_to_leave
74: hub_open
81: import psutil
87: state_text
93: TrayWindow
96: __init__
97: import ctypes as c
98: from ctypes import wintypes as w
99: from kaiyou.hub_desktop import TRAY_EVENT, Tray
106: WindowClass
126: proc
165: menu
183: choose
191: run
196: close
201: open_hub
206: main
215: from kaiyou.service import KaiYouService
### kaiyou-app/kaiyou/live_center.py (156)
2: import json
3: import os
4: from pathlib import Path
5: import tkinter as tk
6: from tkinter import ttk
8: from kaiyou import config, learner, winplace
9: from kaiyou.hub import Hub
10: from kaiyou.guide_index import GuideWorkers
11: from kaiyou.dashboard import LearningDashboard
12: from kaiyou.service import KaiYouService
15: _load_placement
30: _maximized
39: _maximize
49: _area_at
54: _HubPlacement
55: __init__
71: capture
86: save
102: main
126: heartbeat
133: close
143: open_monitor
### kaiyou-app/kaiyou/llm.py (475*)
6: import json
7: import logging
8: import socket
9: import threading
10: import time
11: import urllib.error
12: import urllib.request
25: OllamaError
29: __init__
40: classify
52: _is_yes
56: _clip_middle
68: estimate_tokens
75: fit_messages
111: Cancelled
115: ToolCalls
122: LLM
123: __init__
132: note
137: pop_notices
144: base
147: _open
173: _open_cancellable
179: work
200: _json
208: _keep_alive
217: _options
224: is_up
236: list_models
240: loaded_models
244: has_model
253: chat_stream
260: use = self._pick(model)
273: _pick
283: _memory_fallback
299: _chat_stream_once
367: cancel_all
382: chat
417: embed
433: pull
449: unload
457: close
459: from . import owned
463: remaining
### kaiyou-app/kaiyou/manifest.py (188)
20: from __future__ import annotations
22: import time
24: from . import config
33: _registry
34: from .capabilities import get_registry
38: rows
48: summary
58: _tier_word
63: _line
70: _block
92: text
109: clear_cache
114: _studio_line
117: from . import studio_bridge
129: _approved_line
132: from . import approvals
145: _manifest_text
176: run
### kaiyou-app/kaiyou/markdown_import.py (118)
2: import os
3: import hashlib
4: import re
5: import stat
6: from pathlib import Path
8: from kaiyou import brain
14: is_link
19: candidates
27: report_error
38: read_passages
58: from kaiyou.study_outline import topics
63: _focus_outline
76: import_notes
### kaiyou-app/kaiyou/media_text.py (328*)
7: import json
8: import os
9: import re
10: import shutil
11: import subprocess
12: import sys
13: import tempfile
14: import time
23: MediaError
27: Stopped
31: tools_dir
32: from kaiyou import config
36: ready
49: setup_text
59: _python
66: _launch
68: from kaiyou import owned
76: _run
78: from kaiyou import owned
99: _work
119: transcribe
131: _ytdlp
135: install
177: _plain_error
185: _url
192: _track
204: _audio_format
228: fetch_video
259: from kaiyou import readers
283: _mark
288: _speech
290: from faster_whisper import WhisperModel
308: _model
310: from faster_whisper.utils import download_model
315: _main
### kaiyou-app/kaiyou/memory_io.py (196)
7: import json
8: import os
9: import sqlite3
10: import time
12: from . import config
13: from .store import KINDS, norm_text
21: default_export_path
25: export_data
45: _loads
53: export_file
64: import_data
83: _merge_data
125: _int
132: _num
140: import_file
154: _size
158: run
### kaiyou-app/kaiyou/model3d.py (427*)
14: import ast
15: import json
16: import os
17: import re
18: import subprocess
19: import sys
20: import time
22: from kaiyou.videogen import creations_dir
50: validate_script
58: bad
112: extract_code
121: slugify
126: output_stem
131: find_blender
139: from .powertools import _find_tool
145: import glob
146: import shutil
161: import sys, os, math, json, builtins
162: import bpy
163: from mathutils import Vector
170: _imp
236: build_wrapper
240: _run_blender
257: _error_tail
275: _default_llm_fn
276: from . import config
277: from .llm import LLM
285: _result
292: _write_sidecar
297: _process
367: generate
374: fn = llm_fn or _default_llm_fn()
383: retry
394: run_script_file
411: run
418: gen
426: from kaiyou import jobs
### kaiyou-app/kaiyou/model_setup.py (233)
16: import json
17: import os
18: import shutil
19: import sys
21: from . import config
38: variant_name
42: recommend
44: from . import hwprofile
74: size_gb
79: _size_text
84: download_text
99: install
105: from .llm import OllamaError
138: plan_text
151: create_variant
156: from .llm import OllamaError
161: apply
168: set_keep_alive_env
172: import winreg
173: from . import journal
190: opencode_config
203: write_opencode_config
205: from . import journal
223: ollama_installed
### kaiyou-app/kaiyou/music.py (135)
9: import json
10: import os
11: import subprocess
12: import sys
35: _load
41: import commands as flc  # FL Companion's commands module
42: import music_engine as me
46: _state
57: _ok
64: run
122: import fl_help
### kaiyou-app/kaiyou/optimize.py (863*)
14: import os
15: import re
16: import shutil
17: import subprocess
18: import sys
20: from kaiyou.replies import reply as _r
129: _ps
139: _run
146: _reg
150: import winreg
157: probe_ram
170: probe_rebar
180: probe_hvci
185: probe_power
191: probe_gamemode
196: probe_disks
209: probe_startup_count
214: import winreg
232: _tip
239: scan
304: apply
319: from kaiyou import journal
324: import winreg
344: myths
383: _appx_list
393: _save_backup
394: import json
406: debloat
450: from kaiyou import journal
460: import winreg
472: undo
473: import json
485: import winreg
506: _dir_size
507: import time
520: _proc_running
527: chrome_check
528: import json
597: from kaiyou import journal
611: _startup_entries
615: import winreg
633: _temp_size
638: maintenance_check
640: import json, time
680: on_idle
718: _doctor_probe
719: import concurrent.futures as cf
725: _pending_reboot
730: import winreg
740: _uptime_days
744: import ctypes
751: doctor
764: import ctypes
840: run
### kaiyou-app/kaiyou/owned.py (299)
6: from contextlib import contextmanager
7: import errno
8: import json
9: import os
10: import subprocess
11: import sys
12: import threading
13: import time
26: import sys, psutil
49: _make_job
50: import ctypes
51: from ctypes import wintypes
64: Basic
71: IoCounters
74: Extended
90: _guard
107: import psutil
125: lease
131: import msvcrt
134: import fcntl
146: track
155: running
160: kill_tree
165: import psutil
186: start_ollama
194: import psutil
201: _ours_file
202: from kaiyou import config
206: _write_ours
212: _forget_ours
219: _Adopted
222: __init__
226: poll
232: wait
235: kill
239: adopt_ollama
250: import psutil
262: stop_ollama
286: stop_all
### kaiyou-app/kaiyou/pctools.py (1716*)
14: from __future__ import annotations
16: import csv
17: import fnmatch
18: import glob
19: import heapq
20: import io
21: import json
22: import os
23: import platform
24: import re
25: import shutil
26: import socket
27: import subprocess
28: import sys
29: import tempfile
30: import threading
31: import time
32: import urllib.request
37: import psutil  # type: ignore
42: import ctypes
43: from ctypes import wintypes
44: import winreg
82: _res
86: _human
97: _cell
101: _table
107: _bar
114: _split_yes
122: _num
129: _short
138: _decode
153: _sh
169: _ps
178: _Bg
181: __init__
186: _go
192: get
197: _reg_get
211: _MEMSTAT
219: _cpu_times
226: f
237: _cpu_percent
249: _mem
270: _uptime
282: _fmt_dur
290: _drives
320: _procs
359: _agg
375: _nvsmi
388: _nv_query
401: _gpus
410: _ollama_loaded
433: cmd_pc
493: cmd_top
543: _generic_gpu_lines
546: from . import hwprofile, polite
564: cmd_gpu
613: _is_link
632: _clean_arg_path
637: cmd_big
648: push_file
654: file_size
735: _clean_targets
755: _browser_caches
769: _age_ts
776: _scan_tree
808: _dir_size
812: cmd_clean
872: from kaiyou import journal
886: _exe_of
892: _approved
916: cmd_startup
974: _find_roots
989: cmd_find
1037: _find_fl
1059: kaiyou_home
1063: _startmenu_match
1082: _launch
1092: cmd_open
1149: _local_ips
1169: _gateway
1185: _ping
1202: _tcp_ms
1211: _dns_ms
1220: cmd_net
1228: fmt
1269: _norm
1274: _kill_pid
1285: import signal
1292: cmd_kill
1341: _power_plans
1352: _switch_plan
1368: cmd_power
1392: _physical_cores
1428: _cpu_name
1443: _os_name
1464: _gpu_names
1478: cmd_sysinfo
1502: _parse_winget
1521: cmd_updates
1556: _audio_endpoints
1589: _asio_drivers
1618: cmd_audio
1647: cmd_boost
1697: run
1701: fn = _HANDLERS.get(key)
### kaiyou-app/kaiyou/plugins.py (860*)
13: on_load
14: on_idle
25: import ast
26: import hashlib
27: import importlib.util
28: import json
29: import logging
30: import os
31: import re
32: import shutil
33: import stat
34: import subprocess
35: import sys
36: import tempfile
37: import threading
38: import time
39: import traceback
40: import urllib.request
41: import zipfile
43: from . import __version__, config, safe_archive
48: _min_version
64: flip
69: wordcount
76: eli5
92: import time
95: hello
100: brainstorm
108: on_load
113: on_idle
126: PluginContext
127: __init__
131: ask
135: stream
141: _safe_name
146: _vtuple
150: _rmtree
152: onerror
167: _files
177: _file_hashes
188: tree_hash
195: _tree_size
199: _git
203: _run_git
244: _dotted
255: scan_source
259: flag
299: scan_tree
315: format_flags
332: resolve_source
362: fetch
397: read_manifest
433: PluginManager
434: __init__
448: folder
451: _reg_path
454: registry
462: _save_registry
469: ensure_example
477: _installed
493: load_all
546: _ctx
549: _guard
556: run_idle
576: run
598: command
630: report
662: _stage
667: _preview
690: install
731: _find
738: update
784: _to_trash
796: remove
811: set_enabled
822: new
841: search
### kaiyou-app/kaiyou/polite.py (563*)
14: import ctypes
15: import os
16: import subprocess
17: import sys
18: import threading
19: import time
20: from collections import deque
38: is_audio_app
49: background_thread
73: background_child
84: _notification_state
96: _FT
100: _ft
104: _cpu_counters
121: _cpu_delta_percent
125: cpu_percent
142: _cpu_sampler
162: cpu_percent_recent
183: linux_on_battery
192: read
209: parse_pmset_batt
219: _mac_on_battery
234: on_battery
240: SPS
253: running_audio_app
262: import psutil
286: _PDH_FMT
290: _PDH_ITEM
294: _nvidia_percent
295: import shutil
305: _windows_3d_percent
336: _linux_sysfs_percent
338: import glob
349: gpu_percent
376: _RECT
380: _MONITORINFO
387: x11_state_is_fullscreen
398: parse_xprop_window
410: _xprop
414: x11_fullscreen_app
425: import shutil
446: import psutil
458: fullscreen_app
498: import psutil
507: user_busy
522: user_needs_pc
537: ok_to_work
### kaiyou-app/kaiyou/powertools.py (2769*)
13: import array
14: import glob
15: import hashlib
16: import html as html_mod
17: import json
18: import math
19: import os
20: import re
21: import shutil
22: import subprocess
23: import sys
24: import tempfile
25: import threading
26: import time
27: import urllib.parse
28: import urllib.request
29: import zipfile
30: import zlib
31: from concurrent.futures import ThreadPoolExecutor
32: from html.parser import HTMLParser
34: from kaiyou import owned
37: from . import journal
41: from . import polite
76: kaiyou_home
80: _dir
86: _r
93: _human
101: _q
105: _tokens
126: _split_yes
132: _clean_path
137: _resolve
150: _take_path
159: _short
164: _unique
174: _out
187: _parse_time
207: _fmt_t
214: _num
219: _guard
232: _find_tool
248: import imageio_ffmpeg  # optional: pip install imageio-ffmpeg ships a static ffmpeg
259: _run
269: _fps
278: _probe
351: _vs
355: _as
362: _nvenc_ok
379: _has_encoder
387: _venc
389: from kaiyou import hwenc
403: _kill
410: _ff_progress
449: _job
467: _done
476: _fail
481: _media_summary
498: _atempo
510: _acodec
528: cmd_video
582: build
597: build
631: build
635: from kaiyou import hwenc
647: build
714: _jobgen
724: _simple
728: _v_gif
739: _v_merge
744: sig
792: _loudness
803: _bpm
839: cmd_audiofx
884: gen
950: _pil
954: from PIL import Image, ImageOps, ImageFilter, ImageEnhance, ImageDraw, ImageFont
961: _exif_ifd0
984: _min_exif
991: _jpeg_meta
1004: _strip_jpeg
1032: _strip_png
1048: _strip_webp
1065: _parse_photo_params
1101: _fit
1111: _photo_out
1121: _photo_one
1140: _pil_op
1221: _ff_photo
1274: _photo_info
1310: cmd_photo
1343: gen
1360: _protected
1385: _is_reparse
1397: _journal
1406: _move
1432: _category
1439: _plan_sort
1464: _do_sort
1475: _plan_text
1486: cmd_organize
1509: _autosort_cfg
1517: _autosort_save
1524: _downloads
1528: _autosort_run
1545: cmd_autosort
1581: _walk
1607: _hash
1625: find_dupes
1659: cmd_dupes
1702: _tree_size
1714: cmd_quarantine
1740: _bk_cfg_path
1744: _bk_cfg
1752: _backup_zips
1758: make_backup
1760: import sqlite3
1825: cmd_backup
1843: gen
1863: _fetch
1887: _TextParser
1891: __init__
1897: handle_starttag
1907: handle_startendtag
1911: handle_endtag
1921: _add
1926: handle_data
1933: _squash
1939: html_to_text
1951: _DDGParser
1952: __init__
1956: handle_starttag
1976: handle_endtag
1982: handle_data
1987: _ddg_url
1998: parse_ddg
2013: _search
2038: _read_page
2049: _literal_markdown
2054: _local_research
2093: cmd_research
2120: cmd_web
2150: _amount
2172: _fmt_price
2179: _walk_ld
2209: _MetaParser
2210: __init__
2214: handle_starttag
2230: handle_endtag
2236: handle_data
2243: extract_price
2288: _prices_path
2292: _prices_load
2300: _prices_save
2307: _check_item
2336: cmd_price
2343: look
2366: cmd_track
2392: cmd_prices
2414: cmd_untrack
2432: _act_path
2436: _act_load
2444: _act_save
2451: _act_flush
2466: _fg_exe
2467: import ctypes
2468: from ctypes import wintypes
2489: _idle_secs
2490: import ctypes
2491: from ctypes import wintypes
2493: LII
2502: _act_loop
2524: _act_start
2533: activity_summary
2550: cmd_activity
2598: _find_blender
2613: ver
2620: _blender_cmd
2631: cmd_blender
2655: gen
2701: on_idle
2753: run
2756: fn = _HANDLERS.get(name)
### kaiyou-app/kaiyou/preferences.py (79)
2: import json
3: import re
4: import unicodedata
15: key
22: recall_key
32: is_recall_reply
36: chat_command
48: conversation_messages
69: prompt_text
### kaiyou-app/kaiyou/profiles.py (140)
2: import os
3: from pathlib import Path
4: import re
5: import stat
6: import subprocess
7: import sys
15: profile_name
22: _directory
34: _profiles_root
43: list_profiles
57: launch_environment
77: main
78: import tkinter as tk
79: from tkinter import ttk
81: from kaiyou import theme, uikit, winplace, winstyle
112: launch
### kaiyou-app/kaiyou/project.py (28)
2: import json
3: from pathlib import Path
8: read_tasks
25: summary
### kaiyou-app/kaiyou/quantum.py (179)
31: from __future__ import annotations
33: import math
34: import random
35: import time
42: Candidate
45: __init__
52: as_dict
56: __repr__
60: _signature
65: Space
68: __init__
76: total
79: probabilities
83: interfere
113: measure
124: collapse
132: vary
158: choose
166: describe
173: seeded
178: stamp
### kaiyou-app/kaiyou/readers.py (278)
5: import html as _html
6: import io
7: import logging
8: import os
9: import posixpath
10: import re
11: import sys
12: import zipfile
13: from urllib.parse import unquote
14: from xml.etree import ElementTree as ET
26: _Bad
30: _Zip
33: __init__
39: names
42: read
50: xml
53: close
57: _safe_xml
64: _local
68: _num_key
72: _join
76: html_text
78: from .powertools import html_to_text
87: _stamp
93: subtitle_text
123: _read_pdf
125: from pypdf import PdfReader
127: from .media_text import tools_dir
131: from pypdf import PdfReader
138: _read_docx
148: _read_pptx
162: _read_xlsx
197: _odf_text
214: _read_odt
229: _read_epub
266: read_document
274: fn = _READERS.get(ext)
### kaiyou-app/kaiyou/recipes.py (247)
37: from __future__ import annotations
39: import json
40: import re
41: import time
43: from . import hexstore
55: key
61: Recipe
62: __init__
72: as_dict
76: __repr__
80: _store
84: _clip
89: _from_json
99: get
107: all_recipes
122: find
141: _steps_of
149: learn_from
156: from . import studio_bridge as SB
164: from . import references
183: _trim
193: adapt
195: from . import workplan as W
212: plan_from
214: from . import workplan as W
219: forget
232: describe
243: describe_all
### kaiyou-app/kaiyou/references.py (246)
29: from __future__ import annotations
31: import json
32: import os
33: import re
34: import time
35: import urllib.parse
36: import urllib.request
38: from . import hexstore
53: Reference
56: __init__
60: as_dict
64: __repr__
68: _slug
72: KEY
76: _clean
81: _store
85: _get
96: _fetch_default
100: _search_title
112: _summary
128: stored
140: fresh
149: lookup
160: from . import polite
182: facts
191: brief
207: sources
217: remember_source
239: describe
### kaiyou-app/kaiyou/replies.py (7)
4: reply
### kaiyou-app/kaiyou/safe_archive.py (110)
5: import hashlib
6: import os
7: import stat
8: import urllib.request
9: import zipfile
14: _mb
18: _inside
23: extract
70: _HttpsOnly
71: redirect_request
80: download
### kaiyou-app/kaiyou/safemode.py (133)
11: import json
12: import logging
13: import os
14: import sys
15: import threading
16: import time
18: from kaiyou import config
26: _marker
30: _read
38: _write
49: begin
65: mark_healthy
75: healthy_timer
82: is_safe
86: reason
90: install_hooks
92: thread_hook
102: recent_errors
111: run
### kaiyou-app/kaiyou/seed_guides.py (25)
2: from pathlib import Path
3: from kaiyou import absorb, guide_catalog
6: main
### kaiyou-app/kaiyou/selfrepair.py (1100*)
22: import ast
23: import difflib
24: import hashlib
25: import json
26: import logging
27: import os
28: import re
29: import shutil
30: import subprocess
31: import sys
32: import tempfile
33: import threading
34: import time
36: from . import config, owned
59: root
63: _index_path
67: load_index
82: save_index
91: _update
100: get
107: status
115: collect_errors
153: _rel
164: improvement_target
167: from . import evolve
182: _command_file
184: from . import commands
185: import inspect
187: fn = spec["fn"] if spec else None
199: _ignore
207: stage_dir
212: _link_or_copy
223: _tree_copy
238: make_stage
254: _sha
267: _file_digest
293: tree_hash
306: tests_for_changed
343: _excerpt
384: _lessons
397: _streamed
402: watch
424: ask_patch
441: _risk_count
442: from .plugins import scan_source
446: apply_edits
499: _has_pytest
507: _Stopped
511: _user_busy
513: from . import polite
519: _check_busy
525: _kill_tree
534: import psutil
549: run_tests
602: run_tests_for_change
620: baseline
640: judge
660: _new_id
664: attempt
746: _finish
768: _stopped
789: _log
796: next_work
820: _guess_files
831: run_cycle
850: start_background
858: _bg
860: from . import polite
870: on_idle
889: diff
896: lines
907: try_version
938: apply
940: from . import journal
966: from . import evolve
987: _restore
997: discard
1007: queue_goal
1016: prune
1032: register
1036: _selfrepair
1041: _selfbuild
1052: cmd_selfrepair
### kaiyou-app/kaiyou/server.py (220)
6: import argparse
7: import json
8: import logging
9: import threading
10: import urllib.parse
11: from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
12: import os
18: _Server
23: make_handler
26: Handler
30: log_message
34: _send
42: _body
52: _allowed
58: _route
64: fn = ROUTES.get((method, url.path))
79: do_GET
82: do_POST
86: root
90: status
93: commands
96: items
99: items_add
104: items_update
109: items_delete
113: ask
118: from .llm import OllamaError
125: chat
141: focus
149: shutdown
169: _quit
180: start_api_server
189: main
190: import sys
198: from .service import KaiYouService
### kaiyou-app/kaiyou/service.py (393*)
7: import logging
8: import logging.handlers
9: import os
10: import re
11: import shutil
12: import sys
13: import threading
15: from . import commands, config, firstrun, model_setup, preferences
16: from .brain import Brain
17: from .inference import InferenceProvider
18: from .config import Config
19: from .llm import LLM, NOT_INSTALLED, Cancelled, OllamaError, _is_yes
20: from .plugins import PluginManager
21: from .store import USER_KINDS, Store
27: setup_logging
46: _title
51: KaiYouService
52: __init__
65: from . import safemode
78: from .agent_runtime.chat import Team
85: _ctx
91: status
100: needs_setup
105: friendly_error
119: _pull_pending
138: commands
141: activity
145: working_on
149: conversations
152: conversation
160: delete_conversation
164: _foreground_answer
169: chat
218: from . import evolve
267: _notices
274: stop
281: feedback
286: _pub
290: items
298: add_item
310: update_item
319: delete_item
324: alerts
327: dismiss_alert
331: settings
334: update_settings
345: import_file
362: ask
366: shutdown
372: from . import safemode
382: from . import owned
390: from . import learn
### kaiyou-app/kaiyou/shared_contracts.py (142)
3: import re
13: ContractError
16: __init__
22: _fields
27: _version
32: _identifier
37: _text
42: _identifiers
53: _path
62: validate_application
76: negotiate_api
86: validate_asset
100: validate_project
120: validate_event
131: resolve_asset_event
### kaiyou-app/kaiyou/skeletons.py (292)
17: from __future__ import annotations
19: import sys
20: import time
23: motion_ok
34: import ctypes
40: import subprocess
51: motion_delay
63: skeleton_widths
69: skeleton_colours
74: shimmer_step
76: import math
81: notice_colours
93: progress_text
102: toast_seconds
108: _tk
109: import tkinter as tk
113: Skeleton
120: __init__
137: _draw
151: _tick
161: stop
176: Notice
179: __init__
194: _rewrap
200: set
210: dismiss
218: pack
223: Toast
226: __init__
240: dismiss
253: EmptyState
256: __init__
271: pack
276: focus_ring
286: hover
### kaiyou-app/kaiyou/skins.py (1794*)
27: import copy
28: import json
29: import math
30: import os
31: import random
32: import re
33: import threading
34: import time
36: from kaiyou import config
37: from kaiyou.replies import reply as _r
40: from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
47: import numpy as np
107: use Material Generator in the Finish panel: it adds base color, roughness, metal, pearlescent and height
123: _need_pil
129: hex_rgb
139: rgb_hex
144: skins_dir
148: safe_name
153: project_dir
157: _new_id
161: new_layer
187: new_doc
195: _pow2
199: save_project
209: load_project
227: list_projects
238: import_image
251: History
255: __init__
260: push
271: undo
278: redo
297: journal_path
301: _dumps
305: DocTracker
308: __init__
313: reset
318: diff
344: apply_command
379: replay_journal
399: pending_entries
410: _read_journal
411: from kaiyou import editlog
415: recover_project
426: describe_skipped
435: ProjectJournal
438: __init__
439: from kaiyou import editlog
444: record
452: saved
457: close
462: parse_obj
468: idx
502: _uvxy
506: islands_mask
520: uv_wire
549: coverage
554: _shift
560: dilate
585: _noise
602: _thresh_for
614: _field
638: _field_res
644: _solid
648: _thr_mask
652: render_pattern
691: fn
703: fn
775: _font
787: _affine
804: _infinite
821: render_layer
831: make
839: make
880: layer_mask
900: blend_rgb
913: blend_px
931: _img_to_blob
936: _img_from_blob
943: RenderCache
948: __init__
954: _disk_key
955: from kaiyou import diskcache
958: _make
977: get
996: _layer_key
1008: composite_key
1010: from kaiyou import diskcache
1024: composite
1048: _composite
1083: has_target
1088: normal_from_height
1114: quantize_slots
1128: pattern_texture
1138: slot_preview
1146: wear_preview
1180: wear_name
1203: settings_path
1207: clean_settings
1236: normalize_pattern
1246: load_settings
1254: save_settings
1264: file_name
1276: _pick_version
1285: save_tga
1294: tga_header
1302: build_maps
1355: contact_sheet
1391: export
1406: from kaiyou import valve_models
1409: from kaiyou import weapon_library
1436: save_preview
1445: prepare_mesh3d
1472: surface_maps
1482: _hue_rotate
1492: drag_scale_after
1504: _span_pixels
1551: render_3d
1692: _starter_camo
1697: _help
1711: run
1756: from kaiyou import finish_library
### kaiyou-app/kaiyou/skinstudio.py (2502*)
15: import copy
16: import json
17: import math
18: import os
19: import queue
20: import random
21: import subprocess
22: import sys
23: import threading
24: import time
25: import tkinter as tk
26: from tkinter import colorchooser, filedialog, font as tkfont, messagebox, simpledialog, ttk
28: from kaiyou import diskcache, finish_library, learn, skins as sk, theme, uikit, valve_models, weapon_library, winplace
29: from kaiyou.embedded_tool import mount_frame
52: from PIL import Image, ImageTk
57: _get
63: _set
73: _inv
78: draw_icon
83: P
138: Tip
141: __init__
149: _sched
152: _show
163: _hide
175: IconButton
176: __init__
195: _draw
200: set_icon
205: Slider
209: __init__
228: _snap
234: _x
238: _draw
250: _press
256: _release
260: _set_x
265: set
274: get
278: _seed_images
292: _PreviewRenderer
295: __init__
299: render
357: _PreviewClient
360: __init__
366: request
367: from kaiyou import genclient
391: close
397: SkinStudio
401: show
412: mount
417: __init__
478: from kaiyou import winstyle
501: _update_theme
516: F
519: S
522: _style
540: _btn
553: _combo
561: _icon
564: _build
711: _build_presets
729: apply_choice
749: layout
760: _weapon_options
764: _choose_weapon
770: download_workshop_models
777: work
780: progress
795: _on_workshop_ready
809: apply_finish
826: open_material_generator
846: show_seed_previews
873: adopt_seed
883: refresh_preview
906: changed
911: build_controls
915: row
921: pick_kind
948: set_seed
957: reseed
965: apply
994: _free_name
1003: _open_initial
1019: open_path
1036: _set_doc
1050: new_project
1061: open_project
1082: _ask_recover
1089: _offer_recovery
1103: from kaiyou import editlog
1108: _pj_attach
1121: _pj_record
1130: _pj_save
1142: ask_new
1148: pick_project
1155: save
1161: _changed
1176: _autosave
1185: _before
1188: undo
1191: redo
1194: _restore
1211: layer
1215: _insert
1222: add_layer
1236: import_image
1248: add_image
1255: _add_menu
1272: select
1278: move
1287: toggle
1296: duplicate
1306: delete_layer
1318: set_prop
1334: set_mask
1339: set_doc
1347: on_style
1352: _model_source
1355: _sync_model_choice
1365: _restore_model
1387: choose_model
1402: _obj_recent
1410: _remember_obj
1419: pick_obj
1435: _pick_obj_file
1442: load_obj
1446: choose_workshop_model
1453: _load_mesh
1463: work
1472: _on_mesh
1503: _refresh_list
1531: _build_layer_menu
1542: _layer_menu
1547: _layer_menu_from_keyboard
1551: _popup_layer_menu
1558: _update_title
1563: _refresh_all
1568: _section
1572: _row
1578: _note
1582: _grab
1585: _let_go
1589: _slider
1594: on
1601: _swatch
1605: pick
1613: _entry
1620: _refresh_props
1629: _layer_props
1720: _finish_props
1769: _set_pearl_scale
1773: _pick_style
1777: _set_pattern
1788: _seed_from
1794: _dice
1800: _pick_font
1806: _wheel_scroll
1821: view_key
1825: preview_size
1829: schedule_render
1846: _settle
1854: _kick
1862: _worker
1884: idle
1888: _on_render
1903: _zoom_text
1919: _on_resize
1925: fit
1934: _wheel
1942: _pan_start
1945: _pan_move
1952: _move_start
1960: _move_drag
1969: _move_end
1975: _checker
1990: _view_motion
2000: _redraw_tick
2005: _view_settled
2011: _wire_layer
2023: redraw
2040: clamp
2064: show_tab
2084: orbit
2089: _orbit_drag
2094: _preview_shown
2101: _retry_3d_later
2104: again
2112: request_3d
2144: _worker3d
2184: _on_3d
2197: on_wear
2205: export
2217: _start_export
2223: work
2237: _show_export
2243: open_export_folder
2255: _dialog
2263: from kaiyou import winstyle
2269: show_guide
2298: open_settings
2310: row
2316: combo
2349: browse
2367: example
2382: apply_settings
2405: _rebuild_view
2426: _status
2429: _poll
2474: _on_destroy
2478: _release
2499: close
### kaiyou-app/kaiyou/slices.py (115)
24: from __future__ import annotations
26: import threading
27: import time
35: Ticket
38: __init__
44: __repr__
48: busy
54: acquire
76: release
90: wait_for
95: snapshot
102: describe
110: reset
### kaiyou-app/kaiyou/store.py (1097*)
15: import json
16: import logging
17: import math
18: import os
19: import re
20: import sqlite3
21: import threading
22: import time
23: import unicodedata
24: from array import array
27: import numpy as _np
74: stem
85: tokens
91: norm_text
97: jaccard
103: normalize
109: _dot
113: VecIndex
121: __init__
133: reset
140: _load
150: _append
164: _code
170: _flush
182: add
188: remove
193: _remove
210: search
246: trust_level
267: trust_rank
271: _migrate_v2
289: Store
290: __init__
306: _connect
318: _healthy
328: _recover
358: _salvage_table
391: _add_study_columns
398: schema_version
405: _migrate
433: _backup_before_migration
446: _ensure_fts
462: _create_fts
484: _drop_fts
497: rebuild_indexes
514: query
518: execute
523: close
532: kv_get
536: kv_set
540: save_preference
545: preference
550: preferences
553: delete_preference
557: add_alert
564: list_alerts
568: dismiss_alert
577: create_conv
583: get_conv
590: list_convs
594: update_conv
600: delete_conv
606: add_message
614: get_messages
623: count_messages
628: get_message
635: prev_user_message
640: set_rating
645: _item
661: strength
672: add_item
688: get_item
692: get_items
699: update_item
728: delete_item
733: delete_kind
739: touch_items
746: find_exact
752: list_items
767: counts
774: search_items
799: keywords
804: _fts_query
813: _candidates
845: _doc_freq
859: keyword_search_items
886: items_missing_embedding
891: file_mtime
895: replace_file_chunks
926: delete_source
941: knowledge_sources
944: _chunk_rows
951: search_chunks
963: keyword_search_chunks
976: chunks_missing_embedding
979: set_chunk_embeddings
986: clear_embeddings
994: embedding_identity
1005: set_embedding_identity
1017: embedding_dim
1025: embedding_is_current
1037: maintain
1084: status
1090: db_size
### kaiyou-app/kaiyou/studio_bridge.py (471*)
27: from __future__ import annotations
29: import json
30: import os
31: import shutil
32: import subprocess
33: import sys
34: import tempfile
35: import time
36: from dataclasses import dataclass, field
38: from . import hexstore
110: ToolInfo
118: as_dict
123: _first_line
130: _version_of
149: candidates
166: detect
179: detect_all
183: describe_tools
197: Op
227: ops_for
231: op_names
291: _argv_for
321: Run
332: as_dict
338: scratch_dir
345: preflight
361: run
397: from . import hardware_layer as HL
421: reference_for
424: from . import references
431: _record
443: recent_runs
463: describe_run
469: script_for
### kaiyou-app/kaiyou/studio_panel.py (184)
3: import json
4: import threading
5: import tkinter as tk
6: from tkinter import ttk
9: StudioPanel
12: __init__
68: _toggle_details
77: refresh
84: work
100: finish
112: close
116: _read_studio
117: from kaiyou import hardware_layer, hexstore, recipes, studio_bridge
144: _fill_studio
### kaiyou-app/kaiyou/study.py (134)
2: from pathlib import Path
3: import json
4: import re
5: import unicodedata
12: norm
15: page_number
19: run
24: from kaiyou.study_team import run_team
65: save
68: score
116: refresh_watched
117: from kaiyou.markdown_import import import_notes
### kaiyou-app/kaiyou/study_outline.py (165)
3: import re
33: _limited
37: _lines
47: _prose
54: _cloze
66: topics
80: add_points
90: finish_topic
### kaiyou-app/kaiyou/study_team.py (108)
2: from collections import defaultdict, Counter
3: from concurrent.futures import ThreadPoolExecutor
4: from itertools import islice
5: import json
6: import re
7: import threading
8: from pathlib import Path
10: from kaiyou.guide_index import FILE_WORKERS, MAX_JOBS, BATCH_GATE
15: extract
25: analyze
41: connect
60: run_team
### kaiyou-app/kaiyou/theme.py (208)
10: from __future__ import annotations
12: import os
13: import subprocess
14: import sys
53: _rgb
58: _hex
62: luminance
64: lin
71: contrast
78: mix
83: _darken_until
93: accent_colors
108: palette
119: system_prefers_dark
128: import winreg
155: _run
163: resolve_mode
174: active
179: from kaiyou import config
189: pick_font
### kaiyou-app/kaiyou/timebase.py (113)
10: import math
11: from fractions import Fraction
18: parse_rate
45: rate_str
53: _seconds
62: time_to_frame
75: frame_to_time
83: time_str
93: snap_range
101: frame_count
106: timecode

## kaiyou-app/kaiyou/tools
### kaiyou-app/kaiyou/tools/KaiYouDecompile.java (91)
9: import java.io.BufferedWriter;
10: import java.io.FileOutputStream;
11: import java.io.OutputStreamWriter;
12: import java.io.PrintWriter;
13: import java.nio.charset.StandardCharsets;
15: import ghidra.app.decompiler.DecompInterface;
16: import ghidra.app.decompiler.DecompileOptions;
17: import ghidra.app.decompiler.DecompileResults;
18: import ghidra.app.decompiler.DecompiledFunction;
19: import ghidra.app.script.GhidraScript;
20: import ghidra.program.model.listing.Function;
21: import ghidra.program.model.listing.FunctionIterator;
23: public class KaiYouDecompile extends GhidraScript {
26: public void run() throws Exception {

## kaiyou-app/kaiyou/ui
### kaiyou-app/kaiyou/ui/__init__.py (1)
### kaiyou-app/kaiyou/ui/event_pump.py (48)
3: from queue import Empty
4: from time import monotonic
13: poll_window
### kaiyou-app/kaiyou/ui/transcript.py (171)
3: import re
18: md_inline
50: _plain
56: _cells
65: render_md
140: _render_table

## kaiyou-app/kaiyou
### kaiyou-app/kaiyou/uikit.py (98)
11: from __future__ import annotations
13: import sys
20: is_mac
24: mod_name
29: mod_label
33: sequences
41: accel
52: label
58: tip
68: button_order
73: pack_buttons
88: context_sequences
93: bind_context
### kaiyou-app/kaiyou/updater.py (350*)
16: import hashlib
17: import json
18: import os
19: import re
20: import shutil
21: import subprocess
22: import sys
23: import tempfile
24: import time
25: import urllib.request
26: import zipfile
28: from kaiyou import __version__, config, safe_archive
42: _cfg_get
49: source
57: version_tuple
62: _git
67: git_root
83: status
91: _git_status
126: _http_json
133: latest_release
160: _zip_status
179: backup_app
194: restore
202: find_app_root
211: _sha256
219: _download
223: _overlay
252: apply
322: daily_check
### kaiyou-app/kaiyou/valve_models.py (189)
3: from pathlib import Path, PurePosixPath
4: from functools import lru_cache
5: import re
6: import shutil
7: import tempfile
8: import threading
9: from urllib.parse import urlsplit
10: from urllib.request import Request, urlopen
11: from zipfile import BadZipFile, ZipFile
13: from kaiyou import config, skins
36: cache_path
40: _models
60: _catalog
67: _version_catalog
74: _read_cache
81: list_models
86: _stage
121: download
138: install
156: _build_cached
172: build
### kaiyou-app/kaiyou/video_plan.py (260)
32: from __future__ import annotations
34: import hashlib
35: import json
36: import os
37: import time
39: from . import compute_fabric, hexstore, virtual_compute
50: Frame
53: __init__
65: label
68: as_dict
74: _digest
79: VideoPlan
82: __init__
99: request
105: cached
119: remember
132: pending
136: resume_from
141: describe
146: as_dict
153: plan_video
159: describe
163: describe_result
180: render
193: from . import hardware_layer as HL
215: from . import slices as _slices
### kaiyou-app/kaiyou/videogen.py (571*)
34: import json
35: import os
36: import re
37: import shutil
38: import sys
39: import tempfile
40: import time
69: check_prompt
84: creations_dir
91: slugify
96: output_stem
101: _result
109: _ff
111: from kaiyou import powertools as pt
119: _encode_args
122: from kaiyou import hwenc
130: _encode
142: kb_filter
162: ken_burns
167: from PIL import Image
187: _even
192: interpolate
210: _write_sidecar
218: pick_path
227: is_cached
233: from huggingface_hub import snapshot_download
240: _wait_polite
244: from kaiyou import polite
262: _default_pipeline_factory
264: import torch  # noqa: lazy, heavy
265: import diffusers
289: import torch_directml
301: run
307: from PIL import Image
315: _use_worker
318: from kaiyou import genclient
324: _worker_factory
325: from kaiyou import genclient
329: _run_guarded
332: from kaiyou import vramwatch
366: _call_video
372: _release_gpu
375: import gc
387: _free_image_engine
398: _frames_to_video
407: from PIL import Image
418: _is_image
422: generate_video
439: from kaiyou import hwprofile
528: _parse
539: run
559: gen
569: from kaiyou import jobs
### kaiyou-app/kaiyou/virtual_compute.py (274)
38: from __future__ import annotations
40: import hashlib
41: import json
42: import time
44: from . import hexstore
53: Request
56: __init__
61: as_dict
64: __repr__
68: fingerprint
76: _rule_key
80: learn_rule
95: rules_for
112: Derivation
115: __init__
121: as_dict
125: derive
153: Answer
156: __init__
164: instant
167: as_dict
171: __repr__
175: VirtualMachine
178: __init__
186: _store
190: remember
201: recall
213: ask
253: remembered_seconds
258: stats
263: describe
### kaiyou-app/kaiyou/vramwatch.py (340*)
20: import json
21: import os
22: import re
23: import shutil
24: import sys
26: from kaiyou.hwprofile import _run as _hw_run
37: VramError
42: _run
46: _torch_free
61: parse_nvidia_free
70: parse_rocm_free
88: _sysfs_amd_free
89: import glob
102: free_ram_gb
105: import psutil
126: free_vram_gb
151: weights_gb
155: from kaiyou import videogen
157: from kaiyou import create
167: need_gb
191: _shrink
200: apply_step
232: Decision
235: __init__
240: label
244: plan
277: one_more
289: describe
306: is_oom
316: learned_start
320: from kaiyou import learn
331: record
336: from kaiyou import learn
### kaiyou-app/kaiyou/weapon_library.py (262)
3: from math import cos, dist, hypot, pi, sin, sqrt
15: _Mesh
16: __init__
23: ring
28: island
37: face
43: strip
52: prism
75: box
78: beam
85: round
98: finish
123: _guard
131: _sight
137: _side_ribs
145: _rifle
171: _pistol
191: _smg
212: _sniper
237: _shotgun
257: build
### kaiyou-app/kaiyou/web_index.py (118)
3: import json
4: import os
5: from pathlib import Path
6: import re
7: import stat
8: import threading
10: from kaiyou import absorb, brain
21: _paused
29: _plain
35: _stamp
39: _read
61: is_web_page
67: passages
79: refresh
### kaiyou-app/kaiyou/webmind.py (565*)
17: import json
18: import hashlib
19: import os
20: import re
21: import sys
22: import threading
23: import time
24: import urllib.error
25: import urllib.parse
27: from kaiyou import config
28: from kaiyou.replies import reply as _r
60: _hexbin
63: import hexbin
67: _root
73: _state_path
77: _load_state
85: _save_state
93: from kaiyou import bandwidth
96: _cfg
100: wiki_url
104: focus_info
113: set_focus
127: stop_focus
134: _focus_plan
148: plan
172: _memory
179: _write_inbox
207: _InvalidSearchResponse
211: _search_titles
229: _next_check
240: _latest_problem
250: _failure_reason
263: learn_cycle
265: from kaiyou import polite
353: from email.utils import parsedate_to_datetime
383: pick_you_topics
415: _today_bytes
425: _learned
429: snapshot
451: status_text
473: subyous_text
496: run
549: on_idle
### kaiyou-app/kaiyou/winplace.py (141)
3: from __future__ import annotations
5: import re
6: import sys
12: parse_geometry
25: format_geometry
29: clamp_geometry
51: dist
58: _fit
67: monitor_work_areas
72: import ctypes
73: from ctypes import wintypes
75: MONITORINFO
82: cb
104: clamp_pane_width
121: dpi_aware
126: import ctypes
135: ui_scale
### kaiyou-app/kaiyou/winstyle.py (53)
9: import sys
20: _colorref
26: apply
30: import ctypes
31: from ctypes import wintypes
37: setattr_
### kaiyou-app/kaiyou/workers.py (354*)
19: from __future__ import annotations
21: import threading
22: import time
23: from dataclasses import dataclass, field
25: from . import hexstore
40: WorkerTask
51: as_dict
57: _store
61: _knowledge
85: _notes
99: _clip
104: _key
108: _write
118: _do_index
125: _do_survey
139: _do_gaps
156: _do_search
176: _do_digest
191: WorkerSupervisor
198: __init__
211: submit
229: _ensure_threads
238: _next
246: _loop
254: _run
277: snapshot
285: latest
288: wait
300: cancel
309: clear
317: shutdown
324: describe
339: shared
350: forget
### kaiyou-app/kaiyou/workplan.py (466*)
26: from __future__ import annotations
28: import json
29: import threading
30: import time
31: from dataclasses import dataclass, field
33: from . import hexstore
42: Sample
52: Governor
58: verdict
70: sample_machine
74: from . import polite
79: import psutil
89: from . import polite
95: import psutil
105: Step
117: as_dict
125: Plan
135: as_dict
141: make_plan
156: from . import studio_bridge as SB
165: describe_plan
178: PlanRunner
181: __init__
197: research
204: from . import references
217: submit
233: _ensure_thread
239: status
246: pause
255: resume
264: stop
278: shutdown
286: _next_plan
296: _loop
309: _advance
324: from . import recipes
346: from . import slices as _slices
365: _collapse
374: from . import quantum
384: _rng
389: _lease_step
394: from . import hardware_layer as HL
404: _run
418: from . import studio_bridge as SB
430: from . import hardware_layer as HL
439: _record
448: describe
459: shared
### kaiyou-app/kaiyou/worldtree.py (314*)
16: from __future__ import annotations
18: import hashlib
19: import math
20: import random
21: import time
46: _rand
52: _norm_source
60: _bucket
69: summarise
80: _segment
87: _grow
128: build
153: _leaves
160: all_segments
167: limb_count
171: branch_summary
181: role_colour
186: leaf_positions
192: WorldTreeView
198: __init__
199: import tkinter as tk
221: set_activity
232: stop
242: start
248: destroy
256: _on_resize
264: redraw
273: _draw_segment
292: _tick
304: _on_click

## kaiyou-app/nova
### kaiyou-app/nova/__init__.py (46)
7: import importlib
8: import importlib.abc
9: import importlib.util
10: import sys
12: import kaiyou as _kaiyou
13: from kaiyou import __version__  # noqa: F401
16: _Alias
17: find_spec
27: create_module
32: exec_module
37: get_code
45: __getattr__
### kaiyou-app/nova/commands.py (2)
2: from kaiyou.commands import *  # noqa: F401,F403

## kaiyou-app
### kaiyou-app/setup_kaiyou.bat (120)
### kaiyou-app/start_kaiyou.bat (9)
### kaiyou-app/stop_kaiyou.bat (13)

## kaiyou-app/tests/blackhole
### kaiyou-app/tests/blackhole/test_autonomous.py (23)
1: import unittest,tempfile,io,random
2: from pathlib import Path
3: from autonomous import Memory,decode_block
4: AutonomousTests
5: setUp
7: tearDown
8: test_repeat
10: test_versions
12: test_protected
14: test_corrupt
16: test_restart
18: test_unknown_codec
19: case
20: test
### kaiyou-app/tests/blackhole/test_blackhole.py (20)
1: import unittest, random, tempfile, sqlite3, math
2: from blackhole import Blackhole, relevance, valid_trial, compile_self
3: from pathlib import Path
4: BlackholeTests
5: test_build
8: test_promotion
11: case
12: test
### kaiyou-app/tests/blackhole/test_genesis.py (23)
1: import unittest,tempfile,shutil
2: from pathlib import Path
3: from genesis import Genesis,discover,policy
4: GenesisTests
5: test_discovery
8: test_unknown
10: test_busy
12: test_budget
15: test_real_learning
### kaiyou-app/tests/blackhole/test_hexbin.py (32)
1: import unittest,tempfile,random,struct
2: from pathlib import Path
3: from hexbin import Memory,Learner,sha
4: Tests
5: setUp
6: tearDown
7: test_01_roundtrip
9: test_02_duplicate
11: test_03_restart
13: test_04_sequence
15: test_05_delta
22: test_06_corruption
24: test_07_budget
26: test_08_search_history
28: test_09_network
30: test_10_optimization
### kaiyou-app/tests/blackhole/test_media.py (35)
1: import unittest,tempfile,io,zipfile,random
2: from pathlib import Path
3: from media import Store,CHUNK
4: MediaTests
5: setUp
7: tearDown
8: test_search
10: test_annotation
12: test_dedup
14: test_zip
18: test_traversal
22: test_budget
24: test_corruption
26: test_duplicate_name
28: test_limit
29: test_restart
31: generated
32: test
### kaiyou-app/tests/blackhole/test_pilot.py (27)
1: import unittest,tempfile,random,struct
2: from pathlib import Path
3: from pilot import *
4: Pilot
5: test_01_roundtrip
7: test_02_dedup
9: test_03_insert
11: test_04_regression
14: test_05_corruption
16: test_06_cap
17: test_07_apply
20: test_08_budget
23: test_09_different
26: test_10_malformed
### kaiyou-app/tests/blackhole/test_stress.py (32)
1: import unittest,random,struct,zlib,lzma,tempfile
2: from pathlib import Path
3: import pilot,codec,hexbin
4: Stress
5: case
6: test
### kaiyou-app/tests/blackhole/test_verified.py (24)
1: import unittest,tempfile,zipfile,io
2: from pathlib import Path
3: from autonomous import Memory
4: Verified
5: setUp
7: tearDown
8: archive
13: test_watch_zip
15: test_atomic_zip
17: test_alias_zip
19: test_audit_corrupt
21: test_audit_empty
23: test_zip_versions

## kaiyou-app/tests
### kaiyou-app/tests/conftest.py (106)
4: import os as _os
6: import pytest as _pytest
10: desktop_launches
12: from unittest.mock import Mock
13: import webbrowser
21: import winsound
28: import tkinter
37: _isolate_env
41: from kaiyou import polite as _polite
49: import gc
65: _opens_windows
67: import inspect
78: fn = getattr(item, "function", None)
86: pytest_collection_modifyitems
99: _generation_in_process
103: from kaiyou import create as _create
### kaiyou-app/tests/fake_genworker.py (69)
3: import os
4: import sys
5: import time
7: from kaiyou import genworker
10: FakeWorker
11: op_echo
16: op_crash
20: op_hang
24: op_oom
27: op_fail
30: op_slow
36: op_t2i
40: op_video
44: from PIL import Image
54: op_decode
57: op_i2i
61: main
### kaiyou-app/tests/fake_service.py (175)
2: import os
3: import shutil
4: import tempfile
5: import threading
6: import time
23: bpm_to_ms
30: FakeService
31: __init__
57: status
64: commands
74: from kaiyou import pctools
81: conversations
85: conversation
88: delete_conversation
91: chat
101: from kaiyou import pctools
119: stop
122: feedback
126: items
129: add_item
135: update_item
143: delete_item
147: settings
150: update_settings
154: import_file
161: alerts
164: dismiss_alert
167: activity
174: working_on

## kaiyou-app/tests/fixtures
### kaiyou-app/tests/fixtures/launcher.ps1 (2)
### kaiyou-app/tests/fixtures/sample_mod.py (10)
1: import json, os
5: Synth
6: play
9: tempo

## kaiyou-app/tests
### kaiyou-app/tests/mock_ollama.py (154)
2: import hashlib
3: import json
4: import math
5: import re
6: import threading
7: import time
8: from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
27: reset
34: fake_embed
46: H
49: log_message
52: _json
60: do_GET
67: do_POST
139: _Server
140: handle_error
144: start
### kaiyou-app/tests/test_agent_chat.py (70)
1: from types import SimpleNamespace
3: import pytest
5: from kaiyou.agent_runtime import CapabilityBlocked, ReadOnlyGateway
6: from kaiyou.agent_runtime.chat import Team
7: from kaiyou.service import KaiYouService
11: svc
12: from kaiyou import polite
20: ask
24: test_shared_results_and_restart
26: reply
43: test_capacity_and_cancel
44: from kaiyou import polite
56: test_empty_model_answer_fails
64: test_gateway_rechecks_registry
65: from kaiyou import capabilities
### kaiyou-app/tests/test_agent_invalid_calls.py (70)
1: import json
2: from unittest.mock import Mock
4: import pytest
6: from kaiyou import agent_tools
7: from kaiyou.agent_runtime import llm_executor
8: from kaiyou.agent_runtime.contracts import AgentResult, AgentTask, TaskBudget, TaskOutcome
9: from kaiyou.agent_runtime.roles import AgentRole
13: test_bad_arguments_never_invoke_no_input_tool
21: test_search_requires_string
31: test_executor_checks_whole_batch_before_dispatch
43: test_executor_bounds_dependency_results_as_untrusted_data
### kaiyou-app/tests/test_agent_runtime_contracts.py (42)
1: from kaiyou.agent_runtime import (
13: test_role_catalog_covers_supervisor_and_worker_roles
18: test_task_contract_keeps_shared_context_as_references
34: test_plan_can_request_extra_roles_with_a_hardware_ceiling
### kaiyou-app/tests/test_agent_runtime_engine.py (552*)
1: import dataclasses
2: import threading
3: import time
5: import pytest
7: from kaiyou.agent_runtime import (
11: from kaiyou.agent_runtime.contracts import TaskOutcome, TaskStatus
12: from kaiyou.agent_runtime.state import INTERRUPTED_QUEUED, INTERRUPTED_RUNNING
13: from kaiyou.agent_runtime.validation import MAX_DEPTH, MAX_TASKS_PER_PLAN
19: task
24: plan
28: problems
34: FakeModel
35: __init__
39: chat
44: Fake
46: __init__
53: execute
67: make
70: build
82: status
87: test_valid_plan_inherits_and_fills_budgets
93: test_unset_plan_budget_gets_safe_default_not_unlimited
99: test_rejects_structure_errors
109: test_rejects_unbounded_or_excessive_budgets
115: test_task_count_and_depth_limits
123: test_child_cannot_exceed_parent_budget_or_capabilities
131: test_ancestor_repeating_objective_and_role_is_a_loop
139: test_runs_in_dependency_order_sequentially
149: test_dependency_results_require_completed_same_plan_records
179: test_parallelism_is_bounded_by_plan_and_supervisor
182: fn
193: test_failed_dependency_blocks_dependents_with_reason
194: fn
206: test_submit_does_not_block_and_ids_cannot_be_reused
217: test_cancel_queued_running_and_children
220: fn
239: test_cancel_plan_cancels_queued
250: test_timeout_enforced_even_if_worker_ignores_it
262: test_model_and_tool_budgets_enforced_by_runtime
265: fn
276: test_tool_budget_and_repeat_detection
277: GW
278: invoke
281: spam
285: repeat
298: test_context_budget_enforced
305: test_spawn_child_counts_toward_plan_limit
308: fn
323: test_spawned_child_cannot_exceed_parent
326: fn
338: test_waits_while_owner_is_busy_then_runs
351: test_running_task_pauses_between_calls_when_busy
356: fn
374: test_foreground_goes_before_queued_background
379: bg
391: fg
402: test_one_model_one_lease_at_a_time
406: use
419: test_state_survives_restart_and_interrupted_work_is_not_rerun
422: from kaiyou.agent_runtime.validation import validate_plan as vp
442: test_corrupt_state_file_is_set_aside
449: test_snapshot_unknown_task_raises
455: test_gateway_allows_only_permitted_readonly_and_reports_blocked
470: test_default_lookup_uses_agent_tools_readonly_set
471: from kaiyou.agent_runtime.gateway import lookup_capability
478: test_blocked_capability_marks_task_blocked
488: test_llm_executor_runs_tool_loop_through_runtime
501: test_llm_executor_reports_blocked_tool
510: test_repeated_runs_have_no_race
517: test_scheduler_sleeps_when_there_is_no_work
530: test_children_stop_when_their_parent_times_out
533: work
546: test_pruning_never_drops_a_plan_that_is_being_added
### kaiyou-app/tests/test_agent_tools.py (203)
1: import threading
2: from unittest.mock import Mock
4: import pytest
6: from kaiyou import agent_tools
7: from kaiyou.brain import Brain
8: from kaiyou.config import Config
9: from kaiyou.llm import LLM, Cancelled, OllamaError, ToolCalls
10: from kaiyou.store import Store
13: Response
14: __init__
17: __iter__
20: close
24: call
28: FakeLLM
31: __init__
34: embed
37: chat_stream
46: make
49: _make
61: test_schema_shape
75: test_allowlist_refuses_unsafe
79: test_allowlist_accepts_readonly
84: test_refused_command_and_wrapping
93: test_readonly_tools_work
100: test_two_round_tool_call_gives_final_answer
114: test_round_cap_forces_plain_final
121: test_fallback_when_tools_unsupported
130: test_config_off_uses_plain_path
136: test_cancel_mid_loop
146: test_chat_stream_without_tools_is_unchanged
160: test_chat_stream_surfaces_tool_calls
171: test_chat_with_tools_returns_message
179: test_empty_answer_after_tool_retries_without_thinking
186: test_empty_plain_answer_retries_once
194: test_the_model_may_ask_a_studio_reading_but_never_run_a_job
201: test_the_model_may_read_what_the_studio_stack_knows
### kaiyou-app/tests/test_answer_sources.py (50)
1: from unittest.mock import Mock
3: import pytest
5: from kaiyou import commands
6: from kaiyou.brain import Brain
7: from kaiyou.llm import OllamaError
8: from kaiyou.store import Store
12: brain
20: sources
25: test_sources_are_scoped_and_redacted
41: test_sources_follow_offline_answer
### kaiyou-app/tests/test_approvals.py (111)
2: import json
3: import os
4: import time
6: import pytest
8: from kaiyou import approvals as A
9: from kaiyou import capabilities as K
10: from kaiyou import commands as C
14: home
19: test_nothing_approved_is_the_default
27: test_approve_then_revoke
37: test_approval_expires
45: test_approval_until_close_has_no_expiry
51: test_broken_file_grants_nothing
63: test_approve_needs_a_name
68: test_command_view
80: test_tier_helpers_agree_with_the_gate_rule
91: test_tier3_is_where_the_v5_plan_said
98: test_the_gate_is_off_by_default_and_turns_on_for_a_gated_command
100: from kaiyou import commands as C2
109: Ctx
### kaiyou-app/tests/test_bandwidth.py (93)
1: from email.message import Message
2: from io import BytesIO
3: from types import SimpleNamespace
4: from unittest.mock import Mock, patch
6: import pytest
8: from kaiyou import bandwidth, webmind
11: test_change_during_download
35: test_active_download_pauses_for_audio
46: test_streaming_download_changes_rate_while_open
62: sleep
67: read
### kaiyou-app/tests/test_blackhole_ext.py (143)
3: import hashlib, os, shutil, subprocess, sys, tempfile, unittest, zipfile
4: from unittest.mock import patch
9: home
15: BlackholeExtensionTests
16: setUp
18: from kaiyou import absorb
21: import genesis
27: tearDown
28: import genesis
31: test_zip_revert_to_earlier_version
32: import autonomous
43: test_zip_member_listing_uses_side_table_and_backfills_old_memory
44: import autonomous
63: test_media_inside_zip_is_analyzed
74: test_tidy_verifies_then_moves_and_revert_restores
87: from kaiyou import journal
91: test_blender_trials_promote_fastest_verified
95: import sys, struct, zlib, time
103: chunk
109: run_blender
126: UpdateValidationTests
127: test_validate_detects_broken_code
129: from kaiyou import evolve
### kaiyou-app/tests/test_brief.py (46)
1: from kaiyou import brief
2: from kaiyou.service import KaiYouService
3: from kaiyou.llm import OllamaError
4: from kaiyou.hub_menu import groups
7: test_attachment_menu
14: test_chat_references
17: chat
20: summarize
35: down
### kaiyou-app/tests/test_budget_failure.py (46)
1: import ssl
2: from urllib.error import URLError
3: from unittest.mock import Mock
5: import pytest
7: from kaiyou import bandwidth, webmind
11: test_certificate_failure_releases_its_reservation
31: test_ambiguous_ssl_error_keeps_reservation_and_cap
### kaiyou-app/tests/test_capabilities.py (283)
2: import ast
3: import os
4: import time
6: import pytest
8: from kaiyou import capabilities as K
9: from kaiyou import commands as C
10: from kaiyou import intent as I
13: FakePlugins
14: __init__
18: cap
24: home
29: legacy_list_commands
47: test_real_registry_is_valid_and_complete
58: test_list_commands_all_names_reserved_names_unchanged
68: test_window_commands_are_reserved_from_plugins
79: test_window_commands_match_the_gui_list
89: test_effects_come_from_facts_only
96: from kaiyou.agent_tools import READONLY_COMMANDS
100: test_tiers_come_from_effect_only
113: test_tier_is_preserved_by_collect_and_checked_by_validate
122: test_plugins_are_unknown_and_broken_entries_are_skipped
134: test_validate_reports_each_kind_of_problem
145: test_route_finds_things_by_plain_words
155: test_route_returns_nothing_for_normal_chat
161: test_route_never_auto_runs_unless_proven_read_only_and_clear
171: test_route_is_pure_and_fast
184: ctx_without_plugins
188: text_of
192: test_unknown_command_keeps_the_spelling_hint_and_adds_meaning_hints
200: test_help_still_shows_exact_commands_and_now_finds_by_words
210: test_hub_commands_are_thin_views
220: test_the_example_in_help_works
221: import re
228: test_status_alone_shows_the_summary_and_counts_as_one_command
229: from kaiyou import evolve
238: test_window_routes_bypass_streaming_queue
239: from unittest.mock import Mock
240: from kaiyou import gui, capabilities
264: test_module_recovers_after_transient_import_failure
265: from types import SimpleNamespace
266: from unittest.mock import Mock
### kaiyou-app/tests/test_center.py (97)
1: from pathlib import Path
2: import json
3: import os
4: import sys
5: import time
7: from kaiyou import center, learn
10: test_worker_states
27: test_suite_exports
30: from suite_events import record_midi
41: test_live_center
42: import pytest
46: from kaiyou import gui, dashboard, create
47: from fake_service import FakeService
48: from test_gui import _pump
49: from dev.report import report
63: has_state
84: test_doctor_distinguishes_disabled_hardware
85: from kaiyou import optimize
### kaiyou-app/tests/test_cli.py (55)
2: import json
4: from kaiyou import cli
7: test_runs_commands_and_flags_failures
15: test_batch_file_and_comments
24: test_confirm_commands_only_describe
32: test_usage_errors
38: test_malformed_batch_reports_an_input_error
46: test_unexpected_chat_error_is_visible_when_streaming
47: from kaiyou.service import KaiYouService
49: fail
### kaiyou-app/tests/test_compute_fabric.py (126)
2: import pytest
4: from kaiyou import compute_fabric as F
7: _Room
13: _Tight
19: test_split_cuts_a_job_into_equal_atoms_and_counts_them
26: test_split_never_goes_past_the_ceiling_or_below_one
31: test_peak_is_the_largest_atom_not_the_sum
38: test_place_gives_every_atom_the_cheapest_tier_that_can_hold_it
44: test_an_atom_too_big_for_the_machine_is_refused_with_its_number
51: test_run_holds_a_slice_per_atom_and_gives_it_back
52: from kaiyou import hexstore
65: test_a_refused_atom_fails_the_job_instead_of_running_anyway
74: test_what_was_priced_and_done_is_reused_by_the_next_job
75: from kaiyou import hexstore
90: test_a_deferred_route_skips_the_atom_rather_than_failing_it
91: _Busy
102: test_describe_reports_atoms_and_the_peak
109: test_a_refused_or_deferred_lease_gives_the_slice_back
110: from kaiyou import hardware_layer as H
111: from kaiyou import slices
121: test_recent_is_newest_first
122: from kaiyou import hexstore
### kaiyou-app/tests/test_core.py (449*)
6: import json
7: import os
8: import shutil
9: import socket
10: import subprocess
11: import sys
12: import tempfile
13: import time
14: import urllib.request
15: import zipfile
26: import mock_ollama  # noqa: E402
32: free_port
40: setup_module
46: from kaiyou.service import KaiYouService
47: from kaiyou.server import start_api_server
54: teardown_module
62: chat
68: run
76: api
88: wait_for
98: test_status_and_commands
109: test_chat_streaming_and_history
122: test_memory_commands_and_retrieval
139: test_ideas_notes_todos
155: test_tools_and_misc_commands
175: test_new_command
183: test_learn_and_summarize
205: test_decompile_and_pc_commands
219: test_background_learning_and_feedback
233: test_items_crud_settings_import_ask_alerts
260: test_consolidate_and_idle_reflect
274: test_plugins_example_and_scaffold
301: _make_plugin_src
309: test_plugin_install_zip_and_git
310: from kaiyou.plugins import scan_source
357: test_api_endpoints
386: test_ollama_down_is_friendly
387: from kaiyou import model_setup
403: test_headless_server_subprocess
425: _ok
444: import traceback
### kaiyou-app/tests/test_craft.py (87)
2: import hashlib, io, json, os, sys, tempfile, unittest, zipfile
6: make_zip
16: Resp
17: __enter__
20: __exit__
24: CraftTests
25: setUp
27: from kaiyou import craft
33: fake
47: test_install_update_rollback_remove
62: from kaiyou import journal
67: test_hostile_zip_refused
75: test_bad_checksum_refused
81: test_list_and_aliases
### kaiyou-app/tests/test_create.py (328*)
2: import json
3: import os
4: import re
5: import sys
6: import tempfile
8: import pytest
12: from kaiyou import create, hwprofile  # noqa: E402
15: hw
23: FakeCfg
24: __init__
27: get
30: update
35: home
63: test_backend_and_profile
68: test_low_ram_caps_profile
72: test_profile_settings_per_tier
84: test_overrides_and_pinned_profile
92: test_parsers
107: test_detect_uses_probe
115: test_hardware_change_notice_once_and_overrides
129: test_encoder_hint_uses_hwenc
130: from kaiyou import hwenc
139: test_naming_and_sidecar
149: test_parse_args
158: FakeEngine
159: __init__
162: t2i
163: from PIL import Image, ImageDraw
175: i2i
179: decode_full
184: run_gen
189: test_draft_then_refine_mid_profile
204: test_draft_then_refine_cpu_and_low
217: test_draft_then_refine_pause_and_safety
229: test_pick_draft_skips_flagged
230: from PIL import Image
236: test_prompt_gate
246: test_missing_deps_message
254: test_setup_plan_per_vendor
255: first_cmd
267: test_setup_needs_yes
277: from kaiyou import journal
281: test_settings_and_hardware_commands
293: test_no_emojis
299: test_perf_helpers_and_idle_timer_safe
300: import contextlib
301: import threading
302: from kaiyou import create
314: test_speedups_are_guarded_and_compile_is_opt_in
316: from kaiyou import create, hwprofile
318: Net
319: to
322: Pipe
### kaiyou-app/tests/test_creative_ui.py (36)
1: from types import SimpleNamespace
3: import pytest
5: from kaiyou import editor, skinstudio, theme
10: test_studio_scale_and_custom_accent
28: test_editor_trim_keys_leave_text_entry_alone
### kaiyou-app/tests/test_dashboard_status.py (182)
1: import os
2: from types import SimpleNamespace
4: import pytest
8: from kaiyou import dashboard
9: from kaiyou.studio_panel import StudioPanel
12: test_worker_report_sources_are_independent
22: unavailable
32: test_dashboard_refresh_recovers_after_report_failure
33: import tkinter as tk
34: from tk_test import tk_available
37: from fake_service import FakeService
38: from test_gui import _pump
45: unavailable
73: test_studio_refresh_uses_one_worker_and_retries_after_error
74: from queue import Queue
75: from threading import Event, get_ident
77: from kaiyou import hardware_layer, hexstore, recipes, studio_bridge
83: detect_all
132: test_studio_pane_resizes_and_refresh_stays_visible
133: import tkinter as tk
134: from fake_service import FakeService
135: from test_gui import _pump
140: read_studio
### kaiyou-app/tests/test_decompiler.py (905*)
7: import base64
8: import gzip
9: import importlib.util
10: import io
11: import json
12: import marshal
13: import os
14: import py_compile
15: import random
16: import shutil
17: import struct
18: import subprocess
19: import sys
20: import tarfile
21: import tempfile
22: import time
23: import zipfile
24: import zlib
30: from kaiyou import decompiler as D  # noqa: E402
37: fx
41: run
54: _vs_node
71: version_resource
80: build_pe
89: alloc
180: setdir
205: build_dotnet_clr
209: S
251: build_pyinstaller
260: add
290: build_class
293: utf8
298: cls
323: axml
326: idx
359: build_dex
376: flp_event
394: u16
398: build_flp
420: build_wav
432: build_midi
440: build_lnk
455: build_asar
473: test_tool_status_shape
482: test_pe_native_imports_version
498: test_pe32_vst3_dll_exports
507: test_dotnet_assembly
521: test_pyinstaller_extraction
542: test_pyc_file
557: test_pyc_version_table
571: test_java_class_and_jar
594: test_javac_real_class
616: test_apk_manifest_and_dex
642: test_zip_with_zipslip_and_nested
663: test_safe_join
671: test_tar_gz_and_plain_gz
698: test_elf_shared_libraries
724: test_flp_project
741: test_flp_legacy_ascii
752: test_wav_midi_media
771: test_powershell_encoded_command
785: test_lnk_and_asar
800: test_office_and_pdf
818: test_never_raises_on_garbage
851: test_huge_sparse_file_is_fast
864: test_report_truncation_budget
878: test_capabilities_and_iocs
901: import traceback
### kaiyou-app/tests/test_diagnostics.py (80)
2: import json
3: import os
4: import zipfile
6: import pytest
8: from kaiyou import diagnostics as D
9: from kaiyou import learn
13: home
19: test_redact_text_removes_paths_and_secrets
27: test_redact_removes_values_under_secret_keys
36: test_bundle_is_a_zip_with_the_expected_files
52: test_the_bundle_never_contains_a_secret_or_the_home_path
64: test_collect_works_when_a_source_fails
65: from kaiyou import hwprofile
71: test_command_reports_the_path
77: test_a_folder_can_be_given
### kaiyou-app/tests/test_diskcache.py (156)
2: import os
3: import threading
4: import time
6: import pytest
8: from kaiyou import diskcache as dcm
12: dc
16: test_key_is_stable_and_sensitive
24: test_roundtrip_and_miss
32: test_corrupt_entries_are_misses_and_removed
45: test_lru_eviction_keeps_recent_and_respects_cap
60: test_cache_off_and_oversize
67: test_file_entries
77: test_concurrent_writers_and_readers
80: worker
97: test_trim_removes_stale_temp_files
107: test_cache_command_status_and_clear
121: test_config_cap_zero_disables
123: from kaiyou import config
133: test_skin_render_cache_disk_tier
135: from kaiyou import skins as sk
### kaiyou-app/tests/test_dispatch.py (130)
2: import pytest
4: from kaiyou import dispatch as D
5: from kaiyou import hexstore
6: from kaiyou import virtual_compute as V
10: store
14: _Room
20: _Tight
26: test_a_learned_rule_answers_the_whole_call_with_no_run
35: test_an_unknown_request_is_computed_in_atoms_on_leased_slices
45: test_the_same_request_twice_is_remembered_the_second_time
55: test_a_request_with_no_way_to_compute_it_is_refused
60: test_a_machine_with_too_little_room_defers_the_call
68: test_the_chain_is_recorded_and_can_be_read_back
74: test_describe_names_the_source_and_the_last_step
82: test_a_half_finished_job_is_not_remembered
85: run
95: test_results_are_remembered_in_the_order_of_the_atoms
102: test_nothing_counts_as_done_when_there_is_nothing_to_run
103: broken
110: test_commands_use_the_shared_store_not_the_chat_database
112: from types import SimpleNamespace
113: from kaiyou import commands, hardware_layer
114: from kaiyou.store import Store
### kaiyou-app/tests/test_editlog.py (209)
2: import json
3: import os
4: import time
6: import pytest
8: from kaiyou import editlog
11: from kaiyou import skins as sk  # noqa: E402
15: home
20: _project
28: test_journal_append_read_and_torn_line
43: test_append_is_cheap_and_fsync_runs_on_a_timer
55: test_doc_tracker_diff_and_replay_roundtrip
78: test_replay_skips_bad_entry_and_continues
95: test_crash_recovery_replays_unsaved_edits
115: test_compaction_after_save_means_nothing_to_recover
129: test_entries_older_than_snapshot_are_ignored
142: test_recover_survives_garbage_lines
157: _media
163: test_editor_session_restore_after_crash
179: test_editor_restore_skips_bad_entries_and_ignores_changed_file
195: test_editor_state_clamped_to_duration
200: test_editor_session_squash_bounds_file
### kaiyou-app/tests/test_editor_recovery.py (58)
1: import queue
2: import subprocess
3: from pathlib import Path
4: from unittest.mock import Mock
6: import pytest
8: from kaiyou import editor
12: ed
19: test_fresh_child_recovers
22: render
36: test_failed_render_preserves_previous_frame
45: test_missing_images_do_not_stop_polling
### kaiyou-app/tests/test_explorer.py (380*)
2: import io
3: import json
4: import os
5: import socket
6: import time
7: import urllib.error
8: from email.message import Message
9: from types import SimpleNamespace
10: from unittest.mock import Mock
12: import pytest
14: from kaiyou import config, explorer, learner, media_text, polite, web_index, webmind
15: from kaiyou.service import KaiYouService
16: from kaiyou.store import trust_level
32: Reply
33: __init__
40: geturl
45: web
50: fake_open
71: svc
80: index
96: test_private_text_never_becomes_a_topic
100: test_unanswered_questions_are_remembered_only_when_learning_is_on
110: test_chat_reports_what_it_missed
117: test_explorer_problems_never_break_the_chat
125: test_a_round_follows_links_checks_pages_and_makes_them_usable
150: test_a_finished_topic_is_not_repeated
160: test_starter_subjects_when_nothing_is_known_about_the_user
166: test_scattered_words_are_not_the_topic
167: from kaiyou.powertools import html_to_text
179: test_languages_of_one_site_are_not_independent
184: test_the_local_model_turns_a_question_into_searches
192: test_follow_up_questions_go_one_step_only
204: test_a_rewritten_search_cannot_change_the_subject
212: test_the_local_model_can_reject_a_page
222: test_question_sites_are_read_through_their_own_service
231: test_a_reworded_search_is_always_checked_by_the_model
243: test_compressed_answers_are_unpacked_within_the_limit
244: import gzip
247: packed
259: test_robots_rules_are_followed
273: test_only_public_https_addresses
281: test_daily_limit_is_shared_and_unused_allowance_returned
290: from kaiyou import bandwidth
295: test_stops_for_a_game_and_keeps_the_topic
302: test_off_means_no_requests
309: test_offline_waits_before_trying_again
316: test_old_unused_pages_go_first
328: test_documents_are_read_in_a_separate_process
329: import zipfile
338: test_videos_come_from_the_open_index_when_set_up
352: test_idle_learning_includes_exploring
353: from kaiyou import absorb, study
364: test_a_phone_called_808_is_not_about_808_drums
365: from kaiyou.powertools import html_to_text
376: test_a_profile_field_can_be_cleared
### kaiyou-app/tests/test_export_presets.py (107)
2: import os
3: import shutil
4: import subprocess
6: import pytest
8: from kaiyou import export_presets as ep
11: test_presets_cover_main_platforms
18: test_youtube_bitrates_follow_published_table
24: test_vertical_preset_builds_vertical_scale
36: test_out_path_never_overwrites
45: test_real_discord_export_fits_limit
59: test_slash_export_with_args_reaches_presets
61: from kaiyou import commands
67: _ffmpeg_or_skip
72: test_psnr_of_the_same_video_against_itself_is_perfect
83: test_a_lossy_reencode_keeps_psnr_above_the_golden_floor
94: import re
100: test_ssim_of_the_same_video_against_itself_is_one
### kaiyou-app/tests/test_finish_library.py (106)
1: from hashlib import sha256
2: from pathlib import Path
4: import pytest
6: from kaiyou import finish_library, skins
12: test_all_finishes_are_distinct_and_seeded
33: test_applied_finish_survives_save_and_exports_exact_render
62: test_unknown_preset_does_not_change_the_project
71: test_field_runs_the_formula_once_over_the_grid_and_matches_the_per_pixel_loop
72: import random
73: from kaiyou import skins
75: import pytest
79: formula
99: test_field_falls_back_when_the_formula_cannot_take_arrays
100: import math
102: scalar_only
### kaiyou-app/tests/test_fl_companion.py (321*)
1: import importlib.machinery
2: import importlib.util
3: import io
4: import json
5: from concurrent.futures import ThreadPoolExecutor
6: from pathlib import Path
7: from types import SimpleNamespace
9: import pytest
15: load_module
24: companion
31: test_simultaneous_exports_preserve_every_file
42: test_beat_and_pack_names_keep_prior_exports
43: from datetime import datetime
45: FixedClock
47: now
55: import render
70: test_settings_recover_bad_fields_and_keep_last_complete_copy
79: fail_replace
89: test_switching_session_saves_edits_and_loads_target
90: Notes
93: get
122: test_freeform_commands_keep_apostrophes_and_invalid_options_report_errors
134: test_watcher_requests_graceful_close_and_tracks_existing_companion
140: launch
157: test_disconnected_monitor_recovers_within_remaining_display
175: test_maximizing_preserves_normal_window_placement
195: test_console_reclaims_old_links_and_yields_between_batches
196: from queue import Queue
197: from unittest.mock import Mock
220: test_companion_rail_dispatch_is_distinct_from_studio
221: from unittest.mock import Mock
222: from kaiyou import commands, gui, music, capabilities, agent_tools
245: test_icon_cache_lifetime_and_recency
246: import gc
247: import weakref
253: from kaiyou import icons
255: Root
256: __init__
259: _root
262: Image
263: __init__
267: put
274: get
295: test_action_keeps_normal_and_hover_images
296: import gc
297: import weakref
299: Image
302: Button
303: configure
308: image
### kaiyou-app/tests/test_genworker.py (376*)
3: import os
4: import sys
5: import threading
6: import time
8: import pytest
12: from kaiyou import genclient, genworker  # noqa: E402
18: client
26: test_request_and_progress
35: test_worker_crash_gives_clear_message_and_next_job_works
46: test_killed_worker_counts_as_maybe_out_of_memory
59: test_hang_trips_the_watchdog
70: test_steady_progress_is_not_a_hang
75: test_cancel_stops_the_worker_and_next_job_works
85: test_out_of_memory_is_an_error_not_a_crash
94: test_idle_worker_leaves_and_comes_back
109: test_start_failure_message
117: test_remote_engine_maps_the_engine_interface
138: FakeEngine
139: __init__
142: t2i
147: decode_full
150: i2i
153: unload
159: make_worker
164: test_genworker_keeps_latents_in_the_worker
176: test_genworker_reports_oom_and_frees_memory
180: boom
189: test_genworker_idle_exit_unloads
198: test_genworker_video_writes_frames_and_swaps_models
199: from PIL import Image
200: from kaiyou import videogen
203: factory
229: video_env
230: from PIL import Image
231: from kaiyou import videogen
244: test_generate_video_runs_in_the_worker_and_cleans_up
254: tempfile_dir
255: import tempfile
259: test_worker_crash_during_video_falls_back_and_app_survives
268: test_worker_crash_without_image_is_a_clear_failure
274: test_frame_list_cleanup
285: test_exit_text_and_modes
294: test_worker_lowers_priority_before_accepting_work
295: from unittest.mock import Mock
296: from kaiyou import polite
311: test_linux_worker_priority_is_thread_local_and_idempotent
312: from types import SimpleNamespace
313: from unittest.mock import Mock
314: from kaiyou import polite
334: test_macos_worker_priority_only_changes_for_a_dedicated_child
335: from types import SimpleNamespace
336: from unittest.mock import Mock
337: from kaiyou import polite
355: test_windows_worker_priority_keeps_background_mode
356: import ctypes
357: from types import SimpleNamespace
358: from unittest.mock import Mock, call
359: from kaiyou import polite
### kaiyou-app/tests/test_gui.py (311*)
6: import os
7: import shutil
8: import subprocess
9: import sys
10: import tempfile
11: import time
19: _pump
29: _shot
39: run_gui_test
40: import tkinter as tk  # noqa: F401
41: from fake_service import FakeService
42: from kaiyou import gui
96: from unittest.mock import Mock
192: test_gui
194: import pytest
196: from tk_test import tk_available
198: import pytest
203: run_editor_test
205: import tkinter as tk
206: from PIL import Image
209: from kaiyou import editlog, editor, powertools as pt
215: fake_ff
230: pump
242: from fractions import Fraction
292: test_editor_journal_timebase_and_drafts
294: import pytest
296: from tk_test import tk_available
298: import pytest
301: import PIL  # noqa: F401
303: import pytest
### kaiyou-app/tests/test_guide_workers.py (286)
1: import json
2: import os
3: import subprocess
4: import sys
5: from pathlib import Path
6: import threading
7: from types import SimpleNamespace
9: import pytest
11: from kaiyou import brain, polite
12: from kaiyou.guide_index import FILE_WORKERS, MAX_JOBS, GuideWorkers, _index_lease
13: from kaiyou.store import Store
16: catalog
22: guides
41: test_indexes_only_changed_guides_and_keeps_index_after_restart
70: test_pause_waits_for_changed_work_and_respects_polite_policy
88: test_jobs_are_real_and_thread_count_is_bounded
95: chunk
110: test_empty_guide_clears_stale_chunks_once
124: test_another_suite_process_cannot_repeat_active_guide_cycle
138: test_pause_during_read_does_not_commit_and_resume_picks_up
144: chunk
167: test_admitted_jobs_follow_the_slot_setting
175: chunk
196: test_workers_and_blackhole_share_current_only_selection
197: from kaiyou import seed_guides
227: test_retire_exact_sources_once_preserving_manual_imports
249: test_bad_catalog_does_not_discard_previous_chunks
261: test_symlinked_guide_is_not_read
272: test_repository_checkpoint_is_searchable_without_handoff
### kaiyou-app/tests/test_hardware_layer.py (121)
2: import pytest
4: from kaiyou import hardware_layer as H
7: _Room
14: _Busy
21: _Tight
27: test_device_numbers_are_clamped_and_pure
34: test_the_router_holds_a_slice_the_machine_can_back
39: test_a_busy_owner_defers_the_slice_not_refuses_it
45: test_a_slice_the_machine_cannot_back_is_refused_with_its_number
51: test_a_named_remote_machine_can_back_what_this_one_cannot
57: test_lease_is_held_only_when_the_route_is_local_now
66: test_release_gives_the_slice_back_and_is_idempotent
72: test_apply_limits_tells_the_tool_how_much_machine_it_may_use
81: test_env_for_caps_the_threads_the_tool_reads
87: test_limits_for_is_pure_numbers
93: test_probe_reports_the_biggest_slice_this_machine_could_back
100: test_describe_says_what_state_the_slice_is_in
107: test_routes_are_recorded_in_the_store
108: from kaiyou import hexstore
115: test_two_leases_in_the_same_moment_are_both_recorded
116: from kaiyou import hexstore
### kaiyou-app/tests/test_hexstore.py (314*)
2: import os
4: import pytest
6: from kaiyou import hexstore
10: home
17: _store
21: test_put_get_and_revisions
35: test_reload_reads_the_same_records
57: test_each_cached_read_observes_another_handles_commit
68: test_unchanged_file_uses_cached_records_after_load_and_write
75: count_unpack
91: test_read_signature_identifies_the_open_file_when_path_is_replaced
104: replace_after_read
117: test_cached_read_retries_when_a_changed_file_is_temporarily_unreadable
118: import builtins
126: locked
140: test_cached_read_distinguishes_disappearance_and_recreation
151: test_verify_detects_damage_and_never_crashes
168: test_missing_file_is_an_empty_store
174: test_budget_and_record_limit_are_refused_not_written
187: test_bad_keys_and_values_are_refused
196: test_search_matches_words_tags_and_key
207: test_remove_and_restore_from_an_exported_copy
228: test_restore_reapplies_metadata_to_unchanged_values
244: test_shared_store_is_one_per_profile
254: test_binary_values_round_trip
262: test_lock_file_is_cleaned_up
268: test_a_stale_lock_is_broken_not_waited_out
279: test_a_store_that_cannot_be_read_right_now_is_not_replaced
280: import builtins
281: import pytest
286: locked
298: test_a_damaged_store_is_kept_for_rescue
299: import os
308: test_logs_keep_only_the_newest
### kaiyou-app/tests/test_hub_desktop.py (250)
5: import ctypes
6: import sys
7: from types import SimpleNamespace
8: from unittest.mock import MagicMock, Mock
10: import pytest
12: from kaiyou import gui as gui_mod
13: from kaiyou import hub_desktop as desk
14: from kaiyou import live_center, owned
17: FakeStore
18: __init__
21: kv_get
24: kv_set
28: FakeVar
29: __init__
32: get
35: set
40: window_hooks
42: enable_dnd
53: tray_class
59: make_windows
73: test_tray_is_off_by_default
84: test_desktop_menu_has_no_post_close_learning_toggle
90: test_live_center_learns_only_during_app_lifetime
135: test_turning_the_tray_on_adds_one_icon_and_remembers_it
146: test_turning_the_tray_off_removes_the_icon
159: test_tray_enabled_at_startup_is_restored
166: test_failed_tray_turns_the_option_back_off
178: test_closing_the_hub_removes_the_icon_and_stops_polling
190: test_close_clears_the_icon_reference
199: test_poll_imports_dropped_files_and_restores_the_window
212: test_reply_finished_alerts_only_while_minimized
227: test_tray_adds_notifies_and_removes_its_icon
244: test_tray_failure_frees_the_loaded_icon
### kaiyou-app/tests/test_hub_menu.py (353*)
6: from types import SimpleNamespace
7: from unittest.mock import MagicMock, Mock
9: import pytest
11: from kaiyou import commands as commands_mod
12: from kaiyou import editor as editor_mod
13: from kaiyou import gui as gui_mod
14: from kaiyou import hub as hub_mod
15: from kaiyou import hub_desktop as desktop_mod
16: from kaiyou import hub_menu as menu_mod
17: from kaiyou import learn as learn_mod
18: from kaiyou import skinstudio as skin_mod
19: from kaiyou import uikit
22: FakeMenu
25: __init__
30: add_command
33: add_cascade
36: add_separator
39: delete
43: configure
47: winfo_children
50: destroy
57: FakeStore
58: __init__
61: kv_get
64: kv_set
73: make_chat
80: menu_env
98: cascade
104: rebuild_commands
111: listed_groups
117: all_command_labels
121: command_entry
128: test_commands_menu_lists_every_service_command_by_group
139: test_commands_menu_matches_the_real_command_list
149: test_commands_menu_rebuild_has_no_duplicates_or_stale_entries
164: test_choosing_a_command_fills_the_draft_and_never_runs_it
175: test_replacing_unsent_text_asks_first
195: fake_widget
201: FakeRailWidgets
204: __init__
207: Button
215: rail
249: test_rail_has_one_icon_per_page
255: test_rail_icon_navigates_to_its_own_page
276: test_rail_icon_opens_the_matching_surface
282: test_main_shell_layout_at_narrow_and_wide_sizes
283: from tk_test import tk_available
287: import tkinter as tk
288: from types import SimpleNamespace
290: from fake_service import FakeService
291: from kaiyou import create, dashboard, gui, hub_desktop
292: from kaiyou.hub import Hub
### kaiyou-app/tests/test_hub_placement.py (62)
1: import json
2: from types import SimpleNamespace
3: from unittest.mock import Mock
5: import pytest
7: from kaiyou.live_center import _HubPlacement, _load_placement
11: test_hub_placement_uses_legacy_size
17: test_hub_placement_recovers_from_disconnected_monitor
26: test_hub_placement_keeps_normal_bounds_while_maximized
47: test_hub_placement_records_monitor_move_while_maximized
### kaiyou-app/tests/test_hwenc.py (61)
2: import pytest
4: from kaiyou import hwenc
8: gpu
9: set_working
22: test_pick_any_vendor
27: test_swapped_gpu_and_user_choice
35: test_rate_args_per_vendor
43: test_cpu_fallback_strips_vendor_options
53: test_export_uses_amd_when_that_is_the_gpu
55: from kaiyou import export_presets as ep
### kaiyou-app/tests/test_inner_prompt.py (134)
1: import json
2: from unittest.mock import Mock
4: from kaiyou import commands, inner_prompt, model_setup
5: from kaiyou.service import KaiYouService
8: service
15: run
20: test_defaults_render_into_system_prompt
30: test_manual_edits_history_and_revert
45: import os
52: test_self_notes_are_sanitized_and_switchable
73: test_idle_self_update_runs_once_per_new_signal
88: test_model_recommendation_by_vram
89: rec
100: test_model_setup_preview_and_opencode_config
120: test_polite_unload_frees_vram_once
125: import threading
### kaiyou-app/tests/test_job_panel.py (59)
1: import os
2: import sys
3: import pytest
5: from kaiyou import jobs
8: test_job_progress
9: from kaiyou.job_panel import row
17: test_native_job_actions
20: from tk_test import tk_available
23: from kaiyou.live_center import LearningDashboard, Hub, KaiYouService, tk, ttk
24: from kaiyou.job_panel import messagebox
### kaiyou-app/tests/test_jobs.py (427*)
3: import json
4: import os
5: import sys
6: import threading
7: import time
9: import pytest
13: from kaiyou import genclient, jobs  # noqa: E402
19: home
24: make_queue
28: Runner
31: __init__
34: start
37: work
41: target
51: join
57: blocker
60: work
68: test_runs_one_job_and_lists_it
76: test_priority_then_first_come
93: test_change_priority_while_queued
107: test_pause_and_resume_a_queued_job
127: test_pause_a_running_job_stops_at_the_next_step
131: work
136: consume
154: test_cancel_queued_and_running
159: long_job
181: test_cancel_stops_the_worker_through_the_queue
189: work
209: test_polite_wait_and_now
223: test_polite_gives_up_after_the_limit
232: test_closing_after_timeout_keeps_failure
243: test_cancel_while_waiting_for_polite
254: test_failed_job_frees_the_queue
257: boom
266: test_dict_and_string_results_are_accepted
271: test_closing_the_generator_does_not_block_others
280: test_restart_lists_unfinished_jobs_as_not_run
300: test_finished_jobs_are_trimmed_and_cleared
309: test_invalid_queue_container_can_start_new_work
316: test_deeply_nested_queue_does_not_prevent_starting
322: test_queue_recovers_valid_rows_and_persists_priority
336: test_queue_writes_to_the_profile_it_opened
346: test_jobs_command
360: work
374: test_jobs_is_a_registered_command
375: from kaiyou import commands
381: test_image_video_and_3d_commands_use_the_queue
382: from kaiyou import create, hwprofile, model3d, videogen
400: test_now_flag_skips_the_polite_gate
401: from kaiyou import create
414: test_real_job_leases_a_hardware_layer_slice
417: from kaiyou import hardware_layer, hexstore
### kaiyou-app/tests/test_labs.py (554*)
4: import json
5: import os
6: import re
7: import socket
8: import struct
9: import subprocess
10: import sys
11: import threading
12: import time
13: import urllib.error
14: import zipfile
15: import zlib
16: from datetime import date, datetime
18: import pytest
21: from kaiyou import labs  # noqa: E402
25: home
35: _shape
45: test_commands_table_and_safe_defaults
57: test_typebeat_parse
65: test_typebeat_kit
66: import random
84: test_tag_limit_long_names
91: test_cover_pillow
96: from PIL import Image
105: test_open_folder_is_quiet_only_in_tests
119: test_cover_parse
124: test_cover_without_pillow
132: test_png_writer_valid
145: _tone
156: test_loudness_and_compare
171: test_master
188: test_release
196: test_release_detects_cover
203: test_splitsheet_validation
218: test_delaytime
225: test_game_scaffold
263: FakeDNS
266: __init__
274: run
287: test_dns_packet_and_parse
294: test_dns_against_local_server
309: test_dns_recommendation
312: bench
319: bench2
325: test_dns_set_never_acts_off_windows
334: test_dns_restore_script
343: test_shadercache_preview_then_clear_and_revert
360: from kaiyou import journal
367: test_shadercache_none
381: test_units
387: test_units_command
404: test_cite_format_crossref
414: test_cite_command_mocked
417: fake_get
432: offline
438: test_html_meta_parser
444: FakeResp
445: __init__
449: read
457: __enter__
460: __exit__
464: test_speedtest_mocked
467: fake_urlopen
474: Conn
475: close
490: test_speedtest_offline
496: test_focus_flow
510: test_focus_streak
518: test_on_idle_finishes_focus
519: from kaiyou import polite
530: test_flpbackup
### kaiyou-app/tests/test_learn.py (133)
2: import sqlite3
3: from contextlib import closing
5: import pytest
7: from kaiyou import hwenc, learn
11: _fresh
17: test_no_paths_or_free_text_are_stored
25: test_preferred_needs_repeat_use_then_wins
35: test_avoid_after_repeated_failures_and_recover
44: test_encoder_choice_skips_a_gpu_that_keeps_failing
54: test_dispatch_records_every_command
55: from kaiyou import commands
57: Ctx
64: test_insights_and_reset
75: test_trim_keeps_file_bounded
82: test_preference_changes_a_default_after_enough_uses_and_follows_a_new_habit
100: test_failed_option_is_skipped_by_the_encoder_choice
106: test_damaged_learning_database_is_kept_and_replaced
116: test_learning_database_has_wal_and_a_timeout
124: test_an_old_learning_database_is_backed_up_before_it_is_upgraded
### kaiyou-app/tests/test_learn_loop.py (245)
2: import os
3: import sys
4: import time
6: import pytest
12: import mock_ollama  # noqa: E402
14: from kaiyou.brain import Brain  # noqa: E402
15: from kaiyou.config import Config  # noqa: E402
16: from kaiyou.llm import OllamaError  # noqa: E402
17: from kaiyou.store import Store  # noqa: E402
20: ScriptedLLM
23: __init__
28: is_up
31: embed
36: chat
42: chat_stream
46: unload
51: env
57: build
68: _learn_turn
73: _system_prompt
78: test_fact_is_learned_stored_retrieved_and_injected
94: test_unrelated_question_does_not_inject_the_fact
102: test_learning_survives_embed_model_missing_then_embeds_later
115: test_exact_duplicate_is_reinforced_not_duplicated_without_embeddings
124: test_learner_failure_keeps_exchange_queued_and_worker_recovers
128: ops
141: test_background_thread_runs_the_loop
155: test_correction_replaces_the_old_fact_instead_of_duplicating
165: test_without_a_correction_cue_both_facts_stay
173: test_update_op_on_a_shown_item_replaces_text
185: test_forget_request_removes_the_matching_fact_without_the_model
196: test_forget_request_with_no_match_changes_nothing
205: test_unused_learned_facts_fade_but_user_facts_do_not
218: test_recently_used_fact_outranks_a_stale_one
231: test_taught_file_reaches_the_prompt
### kaiyou-app/tests/test_learn_options.py (28)
1: from kaiyou.commands import _learn_options
4: test_learn_options_preserve_quoted_windows_paths_and_flags
15: test_learn_options_accept_flags_before_path
26: test_learn_options_reject_missing_topic_and_unknown_flags
### kaiyou-app/tests/test_learner.py (212)
2: import os
3: from pathlib import Path
4: import subprocess
5: import sys
6: import time
7: from types import SimpleNamespace
8: from unittest.mock import Mock
10: import psutil
11: import pytest
13: from kaiyou import absorb, config, learner, owned, polite
14: from kaiyou.brain import Brain
21: home
27: test_blackhole_is_part_of_idle_learning
28: from kaiyou import explorer, study, web_index, webmind
40: test_hub_and_learner_share_the_steps
45: test_nothing_stays_unless_switched_on
55: test_hub_is_recognized_only_while_it_lives
65: test_opening_hub_does_not_wait_without_a_learner
71: brain
77: test_pause_and_games_stop_learning
86: test_blackhole_cycle_stops_when_a_game_starts
89: sleeper
107: test_web_pages_in_the_inbox_are_indexed_once
109: from kaiyou.service import KaiYouService
110: from kaiyou import web_index
111: from kaiyou.store import trust_level
138: import sys
139: from kaiyou import hub_desktop, learner
140: Icon
141: __init__
142: add
143: set_tip
144: notify
145: close
147: Icon
153: start
159: wait_for_lease
170: test_real_learner_leaves_when_a_hub_opens
191: test_learner_without_an_icon_does_not_run
200: test_tray_menu_choices
### kaiyou-app/tests/test_learning_display.py (39)
1: import pytest
5: from kaiyou import dashboard
21: test_web_learning_status
26: test_focus_discovery_is_not_a_saved_page
36: test_throttle_keeps_recent_success_visible
### kaiyou-app/tests/test_learning_storage.py (80)
1: import json
2: import subprocess
3: import sys
4: import time
5: from contextlib import ExitStack
6: from pathlib import Path
8: import pytest
10: from kaiyou import learn
14: profile
20: _legacy_file
30: test_import_is_idempotent_and_retains_legacy_source
41: test_reset_as_first_operation_clears_legacy
49: test_empty_profile_can_reset
56: test_retention_keeps_exactly_the_latest_rows
63: test_concurrent_first_writers_and_live_reads
65: import sys
### kaiyou-app/tests/test_learning_transport.py (47)
2: import ssl
3: from types import SimpleNamespace
4: import urllib.error
5: from urllib import request
6: from unittest.mock import Mock
8: from kaiyou import bandwidth, webmind, polite
11: test_transports_keep_verification_and_route_exact_hosts
27: test_rate_limit_stops_batch_and_honors_retry_after
45: test_retry_legacy_tls_and_recheck_cap
### kaiyou-app/tests/test_llm.py (62)
1: import pytest
3: from kaiyou.llm import LLM, OllamaError
6: Config
7: get
10: active_model
14: Response
15: __init__
19: __iter__
22: close
26: test_chat_stream_requires_ollama_done_marker
42: test_chat_stream_accepts_done_marker
53: test_keep_alive_bare_numbers_are_sent_as_numbers
54: C
55: __init__
58: get
### kaiyou-app/tests/test_local_research.py (57)
1: from unittest.mock import Mock
3: import pytest
5: from kaiyou import powertools
6: from kaiyou.service import KaiYouService
10: service
26: chat
32: test_local_research_cites_indexed_markdown_and_text_without_reopening_source
33: private = tmp_path / "private"
54: test_local_research_usage_and_no_match_stay_offline
### kaiyou-app/tests/test_markdown_import.py (77)
1: import json
2: from unittest.mock import Mock
4: import pytest
6: from kaiyou.markdown_import import import_notes
7: from kaiyou.service import KaiYouService
10: service
19: test_long_note_survives_restart_and_replacement
39: test_folder_and_literal_removal
62: test_topic_focus_keeps_full_text_searchable_and_deep_outline
### kaiyou-app/tests/test_media_text.py (234)
2: import json
3: import os
4: import subprocess
5: import sys
6: import tempfile
7: import time
8: import types
10: import psutil
11: import pytest
13: from kaiyou import media_text as mt
14: from kaiyou import owned
17: import json, os, sys, time
58: box
68: launch
88: setup_ready
98: test_not_set_up
107: test_captions
117: test_audio
130: test_reserve_refused
139: test_stop_kills_and_cleans
148: stop
162: test_transcribe_and_too_long
176: test_live_long_and_bad_url
194: test_install_ok_and_failures
198: import shutil
208: test_process_flags
211: P
214: poll
217: popen
233: test_marks
### kaiyou-app/tests/test_model3d.py (178)
2: import json
3: import os
4: import time
6: import pytest
8: from kaiyou import model3d as m
18: home
23: test_accepts_good_scripts
66: test_rejects_bad_scripts
71: test_getattr_constant_ok
75: test_extract_code
80: test_naming
88: test_pictures_fallback
94: test_wrapper_is_valid_python
98: test_missing_blender
108: _fake_blender
109: fake
120: test_success_flow
132: test_retry_on_blender_error
137: llm
146: test_retry_on_validation_failure_then_give_up
151: llm
158: test_run_script_file
172: test_run_command
### kaiyou-app/tests/test_music_exports.py (31)
2: import random
4: import pytest
6: from kaiyou import music
10: test_repeated_midi_exports_preserve_previous_files
### kaiyou-app/tests/test_neural.py (135)
3: import time
5: import pytest
7: from kaiyou import hexstore, slices
8: from kaiyou.agent_runtime import (AgentPlan, AgentRole, AgentSupervisor, AgentTask, ReadOnlyGateway, TaskBudget,
12: _Exec
15: execute
16: from kaiyou.agent_runtime import AgentResult, TaskOutcome
21: memory
30: _tmp
31: import tempfile, os
35: _supervisor
40: _plan
47: test_a_finished_task_is_written_to_the_shared_memory
59: test_a_task_holds_the_one_slice_and_gives_it_back
69: test_a_held_slice_makes_the_next_task_wait_not_fail
84: test_the_shared_memory_cannot_break_a_task
85: _Broken
86: put
89: get
98: test_context_refs_point_at_what_the_store_already_knows
104: test_agents_of_one_team_share_the_slice
106: import threading
107: from kaiyou.agent_runtime import AgentResult, TaskOutcome
111: Exec
112: execute
### kaiyou-app/tests/test_offline_prompts.py (72)
1: import threading
2: from unittest.mock import Mock
4: import pytest
6: from kaiyou.brain import Brain
7: from kaiyou.llm import Cancelled, NOT_RUNNING, OllamaError
8: from kaiyou.store import Store
12: brain
24: test_offline_prompt_returns_attributed_guide_excerpt
35: test_offline_prompt_returns_only_named_preferences
44: test_offline_ask_preserves_missing_model_status
53: test_offline_fallback_does_not_replace_partial_model_answer
54: interrupted
67: test_cancelled_prompt_does_not_return_local_match
### kaiyou-app/tests/test_old_name.py (65)
2: import json
3: import os
4: import subprocess
5: import sys
7: import kaiyou
8: from kaiyou import config, plugins, powertools
13: _run
19: test_old_imports_are_the_same_modules
28: test_old_module_command_still_runs
33: test_old_environment_names
39: test_old_disabled_modules
44: from kaiyou import commands
49: test_old_backups_are_listed_and_counted
58: test_old_plugin_version_key
64: test_1_5_1_updater_recognises_this_release
### kaiyou-app/tests/test_owned.py (208)
2: import os
3: import subprocess
4: import sys
5: import time
7: import psutil
8: import pytest
10: from kaiyou import owned
19: clean
28: ended
35: gone
44: test_stop_all_ends_tracked_processes_and_their_children_only
57: started
66: test_own_ollama_stops_when_nothing_is_loaded
72: test_own_ollama_stays_for_another_program
79: test_own_ollama_stays_when_its_state_is_unknown
82: broken
88: test_ollama_that_was_already_running_is_never_touched
92: test_service_shutdown_stops_everything
94: from kaiyou.service import KaiYouService
114: test_tracked_process_ends_when_kaiyou_is_killed_hard
131: ours
137: import shutil
158: test_earlier_ollama_of_ours_is_adopted_and_stopped
165: test_adoption_refuses_wrong_creation_time
170: test_adoption_refuses_reused_pid
180: test_adoption_refuses_when_nothing_was_recorded
184: test_service_exit_never_queries_an_external_model_server
185: from kaiyou.service import KaiYouService
191: test_service_shares_one_injected_provider_and_closes_it_once
192: from unittest.mock import create_autospec
193: from kaiyou.inference import InferenceProvider
194: from kaiyou.service import KaiYouService
### kaiyou-app/tests/test_parsers_fuzz.py (207)
7: import io
8: import json
9: import os
10: import random
11: import struct
12: import zipfile
13: import zlib
15: import pytest
17: from kaiyou import powertools, store as store_mod
23: _rand
28: _zip_bytes
37: test_random_bytes_never_crash_zipfile
48: test_truncated_zip_is_refused_cleanly
57: test_zip_namelist_is_not_trusted_for_traversal
71: _wav_bytes
79: test_garbage_is_not_a_wav
86: test_a_real_wav_header_round_trips
96: test_truncated_wav_does_not_crash_the_reader
106: _box
110: test_mp4_boxes_parse_and_garbage_is_refused
129: test_truncated_mp4_box_loop_ends
148: test_obj_text_is_parsed_as_text_not_executed
159: test_random_obj_lines_never_raise
171: test_glb_magic_and_length_are_read_safely
185: test_bad_json_sidecar_is_skipped
194: test_store_text_normalisation_survives_garbage
202: test_fixture_zip_still_opens
### kaiyou-app/tests/test_pctools.py (231)
2: import os
3: import sys
4: import tempfile
5: import time
6: from contextlib import ExitStack
7: from types import SimpleNamespace
8: from unittest.mock import MagicMock, Mock, patch
12: from kaiyou import pctools  # noqa: E402
17: _shape
27: _mk
35: test_commands_table
42: test_every_command_runs_safely
53: test_unknown_and_slash_prefix
59: test_run_never_raises
70: test_clean_preview_does_not_delete
87: test_clean_yes_deletes_only_old_and_never_follows_links
105: scandir_with_link
128: test_age_uses_creation_time_on_windows
137: test_kill_requires_yes
152: test_kill_refuses_critical_and_self
165: test_power_and_boost_require_yes
188: test_big_and_find_in_temp_tree
203: test_winget_parser
214: test_helpers
### kaiyou-app/tests/test_polite_game.py (113)
1: import os
2: import sys
3: import types
5: import pytest
7: from kaiyou import polite
10: test_user_busy_reports_fullscreen_and_audio
23: test_ok_to_work_waits_for_borderless_game
32: test_fullscreen_app_is_safe_to_call
36: _Call
38: __call__
44: test_windows_overlays_are_not_a_fullscreen_app
47: User32
53: GetWindowRect
57: GetMonitorInfoW
66: test_x11_state_is_fullscreen
74: _fake_xprop
75: run
82: test_x11_fullscreen_app_names_the_game
83: import psutil
91: test_x11_fullscreen_app_is_none_when_unsure
99: boom
107: test_fullscreen_app_uses_x11_on_linux_and_none_on_mac
### kaiyou-app/tests/test_polite_gpu.py (69)
1: import time
3: from kaiyou import polite
6: test_gpu_busy_pauses_work
25: test_gpu_percent_without_any_reader_is_none_and_cached
26: import shutil
36: test_gpu_percent_works_without_nvidia
46: test_audio_apps_on_any_os
54: test_real_readers_do_not_crash
61: test_gpu_command_without_nvidia_tool
62: from kaiyou import hwprofile, pctools
### kaiyou-app/tests/test_polite_load.py (118)
2: import time
4: from kaiyou import polite
7: _supply
14: test_linux_battery_discharging_without_mains
20: test_linux_battery_plugged_desktop_or_unknown_is_false
30: test_linux_battery_charging_is_not_battery
35: test_parse_pmset_batt
42: test_on_battery_dispatches_by_platform
54: _reset_cpu
59: test_cpu_recent_uses_fresh_samples_without_blocking
67: test_cpu_recent_never_trusts_a_stale_value
79: test_ok_to_work_waits_when_stale_cpu_would_hide_load
96: test_real_sampler_starts_reads_and_ok_to_work_does_not_block
107: test_wireless_mouse_battery_is_not_the_computer_running_on_battery
108: from kaiyou import polite as P
### kaiyou-app/tests/test_powertools.py (508*)
1: import gzip
2: import io
3: import json
4: import os
5: import shutil
6: import subprocess
7: import sys
8: import time
9: import zipfile
11: import pytest
14: from kaiyou import powertools as pt  # noqa: E402
15: from kaiyou import journal  # noqa: E402
21: out
28: home
39: media
57: fresh
64: test_tokens_and_paths
79: test_video_info_both_probes
88: _ok
95: test_video_ops
125: test_video_merge
138: test_video_missing_and_errors
145: test_audio
163: _make_jpeg_with_gps
164: from PIL import Image
175: test_photo_ops
177: from PIL import Image
204: test_photo_strip_lossless
206: from PIL import Image
218: from PIL import PngImagePlugin
228: _mk
237: test_organize_preview_then_yes_then_revert
253: test_organize_refuses_system
259: test_name_clash
267: test_dupes_quarantine_revert
301: test_quarantine_empty_needs_yes
313: test_autosort
333: test_backup_and_rotation
334: import sqlite3
358: import time as _t
359: from kaiyou import polite
378: test_extract_price
403: test_parse_ddg
409: _fake_fetch
410: f
418: test_research_web_price_track
444: test_research_wikipedia_fallback
453: test_fetch_gzip_and_scheme
454: Resp
457: geturl
460: __enter__
463: __exit__
472: test_activity_unsupported_on_linux
479: test_activity_summary_from_data
485: test_blender
493: test_contract
502: _pc_is_free
505: import time as _t
506: from kaiyou import polite
### kaiyou-app/tests/test_preferences.py (148)
1: from unittest.mock import Mock
3: import pytest
5: from kaiyou import preferences
6: from kaiyou.service import KaiYouService
7: from kaiyou.store import Store
11: service
22: chat
28: test_teach_edit_use_and_remove_in_same_chat
52: test_explicit_teaching_routes_and_keeps_values_inert
66: test_recall_uses_current_value_and_replaces_sources
106: test_recall_leaves_nonexact_questions_to_model
113: test_recall_leaves_pinned_chat_to_model
121: test_invalid_values_do_not_replace_preference
129: test_preferences_are_durable_and_profile_local
143: test_prompt_prioritizes_relevant_preferences_within_a_budget
### kaiyou-app/tests/test_profiles.py (74)
1: import stat
2: from pathlib import Path
3: from types import SimpleNamespace
5: import pytest
7: from kaiyou import config, profiles
10: test_existing_profile_respects_override
22: test_profile_settings_are_separate
47: test_profile_name_rejects_unsafe_names
53: test_existing_reparse_point_is_excluded
58: read_stat
69: test_named_profile_list_is_not_capped
### kaiyou-app/tests/test_quantum.py (59)
2: import random
4: import pytest
6: from kaiyou import quantum as Q
9: test_probabilities_are_weights_over_the_total
15: test_a_superposition_needs_a_candidate
20: test_interference_reinforces_agreement_and_damps_the_loner
29: test_measurement_is_the_same_for_the_same_seed
34: test_collapse_returns_the_winner_and_the_table
41: test_vary_builds_every_combination_and_cost_lowers_the_weight
51: test_choose_returns_one_candidate
56: test_describe_lists_each_candidate_with_its_probability
### kaiyou-app/tests/test_readers.py (193)
1: import time
2: import zipfile
3: from unittest.mock import Mock
5: import pytest
7: from kaiyou import readers
8: from kaiyou.service import KaiYouService
16: make_zip
23: make_epub
39: test_doc_ext
43: test_docx_pptx_odt
61: test_xlsx
71: test_epub_spine_order_and_doctype
76: test_html_text
81: test_zip_bomb_is_refused
92: test_entity_bomb_is_refused
101: test_corrupt_missing_and_wrong_files
113: test_pdf_missing_library_or_bad_file
121: test_pdf_real_text
123: from pypdf import PdfWriter
132: test_pdf_encrypted
134: from pypdf import PdfWriter
147: test_rolling_captions
160: test_srt_numbers_dropped
167: test_text_is_capped
176: test_folder_with_epub_is_learned
### kaiyou-app/tests/test_recipes.py (67)
2: import pytest
4: from kaiyou import hexstore, recipes as R, workplan as W
8: store
12: _plan
19: test_a_finished_plan_becomes_a_recipe
25: test_an_unfinished_plan_is_not_saved
32: test_the_same_recipe_is_bumped_not_duplicated
38: test_find_matches_a_goal_with_different_wording
44: test_adapt_replaces_only_what_was_named
51: test_an_unknown_field_is_refused
57: test_plan_from_a_recipe_is_a_real_plan
63: test_forget_removes_one_recipe
### kaiyou-app/tests/test_references.py (69)
2: import json
4: import pytest
6: from kaiyou import hexstore, references as R
10: store
14: fake_fetch
25: test_lookup_stores_the_reference_with_its_source
32: test_the_second_lookup_is_answered_from_the_store
35: counting
45: test_offline_returns_nothing_without_raising
50: test_facts_are_sentences_a_plan_can_quote
56: test_brief_names_the_topic_and_the_source
61: test_only_https_sources_can_be_added
67: test_describe_counts_what_the_library_holds
### kaiyou-app/tests/test_replies.py (45)
2: import importlib
4: import pytest
6: from kaiyou import replies
7: from kaiyou.replies import reply
12: test_reply_has_the_three_standard_keys
16: test_reply_adds_extra_keys_and_can_override_defaults
23: test_reply_returns_a_new_dict_each_time
29: test_reply_takes_exactly_one_positional_argument
35: test_command_module_uses_the_shared_helper
41: test_powertools_keeps_its_own_confirm_helper
### kaiyou-app/tests/test_runtime_health.py (68)
2: import json
3: import os
4: from unittest.mock import Mock
6: from kaiyou import center, config, service
7: from dev.report import report
10: test_broken_reports_do_not_hide_other_workers
27: test_heartbeat_boundary_and_recovery
37: test_web_learning_requires_opt_in
47: test_chat_cleanup_and_shutdown
52: broken_stream
### kaiyou-app/tests/test_safe_archive.py (163)
2: import hashlib
3: import io
4: import os
5: import zipfile
7: import pytest
9: from kaiyou import safe_archive
12: _zip
23: _tree
27: test_valid_archive
36: test_bad_names_refused_and_nothing_written
45: test_link_refused
55: test_name_resolving_outside_refused
66: test_too_many_files
75: test_too_large_declared
83: test_lying_size_header_stops_at_limit
87: lying_infolist
100: test_not_a_zip
107: Resp
108: __init__
112: geturl
115: __enter__
118: __exit__
122: test_download_ok
125: opener
136: test_download_requires_https
137: opener
144: test_download_redirect_to_http_refused
151: test_default_opener_refuses_http_redirect
153: import urllib.request
159: test_download_size_cap
### kaiyou-app/tests/test_selfrepair.py (391*)
1: import json
2: import os
3: import time
4: from types import SimpleNamespace
5: from unittest.mock import Mock
7: import pytest
9: from kaiyou import commands, journal, selfrepair
15: Cfg
16: get
19: update
23: FakeLLM
24: __init__
28: chat
32: is_up
37: app
54: ctx_with
61: test_collect_errors_dedupes_and_skips_protected
74: test_apply_edits_guards
87: test_stage_hard_links_and_edit_never_touches_the_real_app
103: test_repair_cycle_tests_in_testing_version_then_apply_and_revert
122: test_bad_candidate_fails_and_failed_start_rolls_back
141: test_conflict_when_main_changed
150: test_judge
158: test_try_version_uses_own_port_and_no_self_repair
170: test_commands_registered
174: test_retry_sees_test_failure_and_corrects_itself
185: test_retry_after_import_error_and_rejected_snippet
200: test_judge_unclean_run_without_ids
205: test_game_start_stops_attempt_and_requeues_goal
208: busy
222: test_run_tests_killed_when_user_busy
229: test_streamed_answer_is_cancelled_when_a_game_starts
230: import threading
231: import time as _t
232: from kaiyou.llm import Cancelled
234: stream
247: test_stopped_attempt_leaves_no_testing_copy
250: busy
261: test_build_without_a_test_is_not_ready_and_retries
280: test_tests_for_changed
295: _tree
303: _uncached_tree_hash
308: test_tree_hash_is_unchanged_by_the_cache_and_skips_unchanged_files
322: test_tree_hash_sees_a_same_size_edit_made_right_after_hashing
335: test_tree_hash_sees_size_and_new_files
349: _quick_result
353: _staged
358: fake
367: test_a_quick_failure_stops_before_the_full_suite_and_is_never_accepted
378: test_a_passing_quick_run_still_needs_the_full_suite
383: test_quick_failure_already_failing_in_the_unchanged_app_runs_the_full_suite
389: test_no_tests_collected_does_not_stop_the_run
### kaiyou-app/tests/test_selfsuite.py (248)
2: import io
3: import json
4: import os
5: import subprocess
6: import sys
7: import tempfile
8: import time
9: import unittest
17: fresh_home
24: JournalTests
25: test_moves_revert
27: from kaiyou import journal
43: DailyTests
44: test_remind_and_today
46: from kaiyou import daily
47: from datetime import datetime
60: test_today_screen_time_uses_activity_tracker_format
62: from kaiyou import daily
63: from datetime import datetime
83: OptimizeTests
84: test_shapes_and_safety
86: from kaiyou import optimize
95: PoliteTests
96: test_gate
97: from kaiyou import polite
105: EvolveTests
106: _ctx
107: from kaiyou import config
110: LLM
111: chat
114: is_up
117: list_models
120: Store
121: import sqlite3
124: Brain
125: log_activity
128: Ctx
134: test_build_good_and_bad
136: from kaiyou import evolve
147: test_versions_rollback_selfcheck_usage
149: from kaiyou import evolve
161: WebmindTests
162: test_learn_focus_offline
164: from kaiyou import webmind, polite
167: Resp
168: __init__
171: H
172: get_content_type
176: __enter__
179: __exit__
182: Opener
183: open
206: AbsorbTests
207: test_absorb_recall
210: import psutil  # noqa: F401  (Blackhole's resource policy needs live telemetry)
213: from kaiyou import absorb
215: import genesis
228: BlackholeEngineSuite
229: test_users_engine_tests_pass
### kaiyou-app/tests/test_shared_contracts.py (100)
1: import json
3: import pytest
5: from kaiyou import shared_contracts as contracts
8: application
12: documents
31: test_independent_app_descriptors_exchange_a_json_asset
45: test_version_negotiation_reports_incompatibility
54: test_application_rejects_invalid_api_versions
60: test_document_schema_is_separate_from_api_version
77: test_asset_path_must_be_portable_and_project_relative
85: test_project_rejects_duplicate_asset_ids_or_paths
95: test_asset_event_must_match_project_and_asset
### kaiyou-app/tests/test_skeletons.py (80)
3: import pytest
5: from kaiyou import skeletons
8: test_skeleton_widths_never_zero
16: test_skeleton_colours_follow_theme
23: test_progress_text_and_toast_seconds
34: test_notice_colours_kinds
49: test_motion_ok_returns_bool
56: test_shimmer_step_sweeps_zero_to_one
62: test_skeleton_widget_starts_and_stops
63: from tests.tk_test import tk_available
67: import tkinter as tk
### kaiyou-app/tests/test_skin_preview_worker.py (72)
2: import queue
3: from unittest.mock import Mock
5: import pytest
7: from kaiyou import genclient
8: from kaiyou import skinstudio as studio
12: preview
22: test_start_failure_falls_back_once
31: test_hung_worker_releases_busy_without_local_replay
37: wake
51: test_process_restart
63: test_3d_scene_restored_after_restart
### kaiyou-app/tests/test_skins.py (997*)
7: import json
8: import os
9: import shutil
10: import subprocess
11: import sys
12: import tempfile
13: import time
14: import unittest
42: px
50: write_obj
57: SkinEngineTests
58: setUp
61: from kaiyou import skins
63: from PIL import Image
67: tearDown
71: test_parse_obj_and_islands
90: _grid_mesh
103: test_islands_mask_converts_each_uv_point_once
115: test_uv_wire_matches_a_plain_per_edge_drawing
117: from PIL import ImageDraw
133: test_uv_wire_skips_edges_outside_a_zoomed_view
137: from PIL import ImageDraw
147: test_drag_scale_after_follows_frame_time
156: _fake_studio
157: import threading
158: from types import SimpleNamespace
159: from kaiyou import skinstudio
171: test_drag_frames_use_the_adaptive_scale_and_release_frames_do_not
182: test_nothing_is_rendered_while_minimized_or_hidden
193: test_span_pixels_pick_exactly_the_pixels_the_whole_box_would
225: inside
247: test_dilation_bleeds_edge_colors
261: test_patterns_deterministic_by_seed
273: test_pattern_without_numpy
287: test_blend_modes_math
306: test_masks_transform_text_image
344: _doc_with_targets
356: test_tga_header_size_orientation
386: test_finish_style_texture_sets
415: test_pattern_slots_encoding
429: test_normal_map
440: test_wear_preview_monotonic
464: test_history_undo_redo
486: test_project_roundtrip
497: test_skin_commands
526: test_settings_and_file_names
558: test_no_emoji_in_ui_text
559: import re
566: test_render_3d
570: from PIL import Image
586: _pump
596: _shot
607: run_window_test
608: import tkinter as tk
611: from kaiyou import skins, skinstudio
713: _drop_timers
720: run_recovery_window_test
723: import tkinter as tk
726: from kaiyou import editlog, skins, skinstudio
805: test_window_crash_recovery
807: import pytest
809: from tk_test import tk_available
811: import pytest
814: from PIL import ImageTk  # noqa: F401
816: import pytest
821: test_window
823: import pytest
825: from tk_test import tk_available
827: import pytest
830: from PIL import ImageTk  # noqa: F401
832: import pytest
843: test_material_generator_kinds_and_layers
844: from kaiyou import skins
845: from kaiyou import finish_library as fl
862: test_render_3d_material_shading
863: from kaiyou import skins
864: import pytest
868: from PIL import Image
888: test_prepare_mesh3d_builds_smooth_vertex_normals
889: from kaiyou import skins
890: import pytest
899: test_obj_import_remembers_recent_files_and_settings_keep_them
900: from kaiyou import skins, skinstudio
911: Dummy
921: test_mesh_without_uvs_is_flagged
922: from kaiyou import skins
923: import pytest
935: test_export_retry_after_startup_and_render_failure
936: from unittest.mock import Mock
937: import queue
938: from kaiyou import skinstudio as studio
967: test_seed_images_recover_and_deduplicate
968: from unittest.mock import Mock
969: from kaiyou import skinstudio as studio
980: test_preview_crash_resends_scene_without_local_replay
981: from unittest.mock import Mock
982: import pytest
983: from kaiyou import skinstudio as studio
### kaiyou-app/tests/test_slices.py (109)
2: import threading
4: import pytest
6: from kaiyou import slices as S
10: _clean
16: test_one_slice_at_a_time
23: test_releasing_hands_the_slice_on
31: test_releasing_twice_is_harmless
38: test_the_snapshot_counts_grants_and_refusals
47: test_waiting_for_the_slice_returns_when_the_holder_lets_go
51: waiter
64: test_an_old_ticket_never_frees_someone_elses_slice
73: test_pictures_and_video_stand_in_the_same_line
75: from kaiyou import jobs
81: work
93: test_a_waiting_job_can_be_cancelled_and_a_failed_one_frees_the_slice
95: from kaiyou import jobs
105: broken
### kaiyou-app/tests/test_starter_examples.py (23)
1: import shutil
2: from pathlib import Path
3: from kaiyou.service import KaiYouService
6: test_optional_user_plugin_and_markdown_sample
11: ask
18: from kaiyou.markdown_import import import_notes
### kaiyou-app/tests/test_store_hardening.py (261)
2: import json
3: import os
4: import sqlite3
5: import threading
7: import pytest
9: from kaiyou import memory_io, store as store_mod
10: from kaiyou.store import Store, norm_text
13: _v1_database
30: test_migration_from_current_schema_keeps_all_data
52: test_fresh_database_is_at_latest_version
59: test_corrupt_file_is_kept_and_rows_are_recovered
80: test_file_that_is_not_a_database_is_replaced_not_fatal
91: test_keyword_search_works_without_fts5
105: test_fts_stays_in_sync_on_update_and_delete
115: test_concurrent_writers_and_readers
119: writer
133: test_export_import_round_trip_and_idempotent
152: test_import_rejects_foreign_or_hostile_files
164: test_import_rejects_malformed_collections_without_writing
174: test_import_rolls_back_on_a_write_failure
189: test_maintain_caps_examples_and_compacts
199: test_size_cap_drops_oldest_reference_sources_only
212: test_norm_text
216: test_tagged_vector_search_matches_untagged_filtering
231: test_embedding_identity_records_model_and_dim
246: test_embedding_dim_is_measured_from_a_stored_vector
256: test_a_model_that_changed_size_is_not_current
### kaiyou-app/tests/test_studio_bridge.py (88)
6: import json
8: import pytest
10: from kaiyou import hexstore, studio_bridge as SB
13: test_every_tool_has_a_title_paths_and_an_override
20: test_detect_reports_missing_with_the_places_it_looked
27: test_detect_finds_a_real_file
35: test_operations_are_named_and_tiered
42: test_preflight_explains_what_is_wrong
51: test_blender_argv_is_headless_and_passes_the_arguments_after_a_dash_dash
57: test_unreal_argv_is_unattended_and_headless
63: test_version_ops_do_not_need_a_script
68: test_a_run_with_no_tool_fails_cleanly_and_is_recorded
78: test_recent_runs_reads_back_what_was_recorded
85: test_scripts_are_shipped_for_the_creative_operations
### kaiyou-app/tests/test_study.py (71)
1: import os
2: from kaiyou import study
3: from kaiyou.service import KaiYouService
4: from kaiyou.markdown_import import import_notes
7: test_study_cycle_and_watch
14: chat
47: test_shared_team_persistence_pause_and_refresh
### kaiyou-app/tests/test_study_outline.py (91)
1: from kaiyou.study_outline import MAX_CARDS, MAX_POINTS, MAX_TOPICS, topics
4: test_nested_and_custom_headings_keep_full_breadcrumb
31: test_authored_questions_take_priority_and_code_has_no_effect
57: test_wrapped_prose_and_setext_headings
68: test_large_inputs_have_bounded_output_and_keep_later_headings
79: test_deep_mode_expands_source_backed_points_and_checks
### kaiyou-app/tests/test_theme.py (118)
2: import os
3: import sys
8: from kaiyou import theme  # noqa: E402
13: _pairs
24: test_contrast_math
30: test_light_theme_text_contrast_at_least_4_5
41: test_dark_theme_text_contrast_unchanged_colours
56: test_palettes_have_the_same_roles
63: test_resolve_mode
73: test_system_theme_macos
78: test_system_theme_linux
89: test_system_theme_linux_settings_file
97: test_system_theme_never_raises
98: boom
104: test_spacing_scale_is_ordered
109: test_active_palette_reads_the_saved_choice_and_never_raises
110: from kaiyou import config, theme
### kaiyou-app/tests/test_timebase.py (96)
2: from fractions import Fraction
4: import pytest
6: from kaiyou import export_presets as ep
7: from kaiyou import timebase as tb
12: test_parse_rate_snaps_ntsc_floats
23: test_rate_strings_for_ffmpeg
29: test_one_hour_at_2997_lands_on_the_exact_frame
42: test_no_drift_over_a_million_frames
57: test_rounding_modes_and_snap_range
66: _meta
71: test_export_trim_uses_exact_frames
84: test_export_passes_rates_as_fractions_and_keeps_labels
### kaiyou-app/tests/test_transcript.py (50)
3: from kaiyou.ui.transcript import render_md
6: test_table_headers_stay_visible_before_first_row
22: test_table_rows_keep_aligned_columns_and_narrow_cards
37: test_markdown_preserves_command_copy_and_link_actions
### kaiyou-app/tests/test_trust.py (90)
1: from unittest.mock import Mock
3: import pytest
5: from kaiyou import commands
6: from kaiyou.brain import Brain
7: from kaiyou.llm import OllamaError
8: from kaiyou.store import Store, trust_level
14: brain
24: system
30: test_trust_levels_from_stored_data
41: test_user_fact_beats_web_passage
59: test_web_instructions_stay_untrusted
67: test_nothing_found_only_for_personal_questions
79: test_sources_show_levels_and_stay_readable
### kaiyou-app/tests/test_ui_window.py (421*)
3: import os
4: import sys
5: import tempfile
6: import time
13: _make
14: import tkinter as tk
15: from fake_service import FakeService
16: from kaiyou import create, gui
29: _pump
36: _skip_unless_tk
38: import pytest
40: from tk_test import tk_available
42: import pytest
46: test_sidebar_splitter_saves_and_restores
87: test_right_panel_resizes_persists_and_shows_selection_details
143: test_saved_geometry_off_screen_is_pulled_back
146: import tkinter as tk
147: from fake_service import FakeService
148: from kaiyou import create, gui, winplace
165: test_theme_choice_applies_and_saves
169: from kaiyou import gui, theme
196: _until
206: test_polish_states_focus_and_small_window
210: from kaiyou import gui
228: boom
250: _mock_activity_window
251: from unittest.mock import Mock
252: from kaiyou.gui import KaiYouWindow
269: test_activity_single_flight_and_hidden_window
288: _mock_poll_window
289: from queue import Queue
290: from unittest.mock import Mock
291: from kaiyou.gui import KaiYouWindow
305: test_poll_batches_backlog_in_fifo_order
306: from kaiyou.ui import event_pump
327: test_poll_yields_when_time_budget_expires
328: from kaiyou.ui import event_pump
335: handle
353: test_poll_preserves_streaming_render_cadence
354: from types import SimpleNamespace
355: from kaiyou.ui import event_pump
386: test_poll_recovers_after_callback_error_and_stops_on_close
387: import pytest
392: fail
395: close
408: test_pending_replies_preserve_fifo_order
409: from collections import deque
410: from unittest.mock import Mock
411: from kaiyou import gui
### kaiyou-app/tests/test_uikit.py (76)
2: import os
3: import sys
8: from kaiyou import uikit  # noqa: E402
11: test_modifier_per_platform
17: test_sequences_and_labels
30: FakeWidget
31: __init__
34: bind
38: test_accel_binds_every_sequence
45: test_dialog_button_order
51: FakeButton
52: __init__
55: pack
59: _visual_order
67: test_pack_buttons_visual_order
73: test_right_click_events_follow_the_platform
74: from kaiyou import uikit
### kaiyou-app/tests/test_undo_gaps.py (138)
2: import os
3: import sys
4: import tempfile
5: import time
6: import types
7: from unittest.mock import patch
11: import pytest  # noqa: E402
13: from kaiyou import journal, optimize, pctools  # noqa: E402
19: home
25: _mk
32: FakeWinreg
37: __init__
40: CreateKey
43: K
44: __enter__
47: __exit__
51: SetValueEx
54: DeleteValue
58: test_clean_is_journaled_and_revert_reports_not_undoable
78: test_browser_cache_clear_is_journaled
95: test_cleared_does_not_block_other_entries
106: test_debloat_can_be_reverted
115: fake_ps
119: fake_reg
### kaiyou-app/tests/test_universal.py (414*)
5: import importlib
6: import json
7: import os
8: import pkgutil
9: import socket
10: import sys
11: import threading
12: import time
14: import pytest
20: import mock_ollama  # noqa: E402
21: from kaiyou import config, llm as llm_mod, model_setup  # noqa: E402
25: mock
32: svc
39: from kaiyou.service import KaiYouService
46: chat
51: last_error
57: no_traceback
62: test_defaults_name_no_hobby_or_hardware
71: test_profile_shapes_personality
80: test_old_config_is_migrated_not_asked
92: gpu
112: test_model_fits_hardware
123: test_hardware_unknown_still_gives_a_model
128: test_first_run_flow_skippable_and_never_downloads_without_yes
149: test_first_run_yes_downloads_and_applies
161: test_setup_skip_command
167: test_real_question_mid_setup_is_answered
175: test_setup_without_ollama_installed_explains
186: test_profile_editable_by_command
194: _closed_port
202: test_ollama_not_running
212: test_ollama_not_installed
221: test_model_missing_offers_pull_and_waits_for_yes
234: test_model_missing_then_other_message_cancels_offer
243: test_load_timeout_is_a_short_message_not_a_hang
254: test_server_reports_load_timeout
260: test_stream_cut_midway_keeps_partial_and_says_so
272: test_stream_error_before_text
280: test_very_long_input_is_trimmed_to_num_ctx
291: test_fit_messages_keeps_system_and_newest_user
303: test_empty_reply_gets_a_message
310: test_non_utf8_output_does_not_crash
317: test_stop_during_model_load_returns_quickly
321: run
336: test_stop_midway_keeps_partial
348: test_memory_failure_falls_back_to_lite
359: test_memory_failure_without_lite_model_is_clear
367: test_ask_api_also_falls_back
373: test_every_module_imports_here
374: import kaiyou
390: test_windows_only_calls_fail_politely_off_windows
394: from kaiyou import model_setup as ms, polite, winstyle, hwprofile
402: test_fl_companion_watcher_and_files_load_off_windows
403: import importlib.machinery
404: import importlib.util
405: import py_compile
### kaiyou-app/tests/test_updater.py (225)
2: import hashlib
3: import io
4: import json
5: import os
6: import shutil
7: import subprocess
8: import zipfile
10: import pytest
12: from kaiyou import updater
17: _make_app
30: _zip_of
41: home
46: test_version_compare
52: test_source_is_validated
60: test_git_root_found_above_app_folder
70: test_git_status_and_pull
106: _fake_release
109: download
117: test_zip_update_installs_and_moves_old_files
135: test_zip_update_bad_checksum_changes_nothing
145: test_zip_update_failing_selftest_restores
152: validate
160: test_zip_slip_refused
172: test_up_to_date_and_offline
177: offline
184: test_daily_check_once_a_day
192: test_restore_roundtrip
202: test_safe_mode_after_crashed_start
203: from kaiyou import safemode
220: test_settings_are_read
221: from kaiyou import config
### kaiyou-app/tests/test_valve_models.py (138)
1: from io import BytesIO
2: from zipfile import BadZipFile, ZipFile
4: import pytest
6: from kaiyou import valve_models
20: archive
30: test_archive_is_cached_without_extracting_member_paths
46: test_recently_loaded_mesh_is_cached_without_sharing_mutable_geometry
51: counted_parser
64: test_invalid_archive_preserves_existing_cache
75: test_on_demand_download_reports_progress_then_reuses_cache
79: Response
82: geturl
85: open_
98: _count_opens
105: test_list_and_build_open_the_archive_only_when_it_changed
118: test_a_replaced_archive_is_checked_again
130: test_a_damaged_archive_is_not_remembered_as_good
### kaiyou-app/tests/test_video_plan.py (151)
2: import pytest
4: from kaiyou import hexstore
5: from kaiyou import video_plan as VP
9: store
13: _Room
19: test_a_clip_is_a_plan_of_frames
26: test_the_same_prompt_and_settings_have_the_same_fingerprint
34: test_each_frame_is_rendered_once_on_its_own_leased_slice
44: test_asking_for_the_same_clip_again_costs_no_render
53: test_a_clip_stopped_halfway_resumes_at_the_first_frame_left
56: render_frame
68: test_a_machine_with_no_room_defers_the_frames_instead_of_failing_them
69: _Tight
82: test_describe_names_the_frame_count_and_the_peak
89: test_frames_that_had_to_wait_are_made_later
90: from kaiyou import slices
102: test_no_lease_no_render
103: from kaiyou import hardware_layer as H
104: from kaiyou import slices
113: test_a_clip_whose_files_are_gone_is_made_again
114: frame_file
119: clip
127: test_plan_handoff_keeps_rendering_explicit
128: from types import SimpleNamespace
129: from unittest.mock import Mock
130: from kaiyou import agent_tools, capabilities, commands, jobs, videogen
### kaiyou-app/tests/test_videogen.py (181)
2: import json
3: import os
5: import pytest
7: from kaiyou import videogen as v
10: Frame
11: save
17: home
23: ff
26: fake
36: img
50: test_refuses
55: test_allows
59: test_pick_path
66: test_kb_filter_motions
72: test_fallback_ken_burns
83: test_text_only_without_gpu_needs_image
88: test_refusal_runs_nothing
93: test_model_needs_confirm_then_runs
99: factory
102: run
112: test_model_failure_falls_back_for_image
113: factory
120: test_model_failure_text_only_errors
121: factory
127: test_polite_waits
135: test_polite_gives_up
140: test_interpolate
148: test_encoder_retry_on_cpu
151: fake
162: test_run_command
163: from kaiyou import hwprofile
171: test_failed_model_run_still_releases_gpu
177: boom
### kaiyou-app/tests/test_virtual_compute.py (92)
2: import pytest
4: from kaiyou import hexstore
5: from kaiyou import virtual_compute as V
9: store
13: test_fingerprint_depends_on_what_was_asked_not_on_the_clock
20: test_a_first_ask_computes_and_a_second_ask_remembers
24: run
35: test_a_learned_rule_answers_without_computing
46: test_derive_returns_none_when_the_source_parameter_is_missing
51: test_an_unknown_request_with_no_way_to_compute_it_is_refused_not_invented
57: test_what_was_computed_is_stored_with_what_it_cost
64: test_stats_count_what_was_instant
74: test_describe_says_where_the_answer_came_from
82: test_rules_are_read_back_from_the_store
87: test_an_exact_answer_beats_a_derived_part_of_it
### kaiyou-app/tests/test_vramwatch.py (323*)
3: import json
4: import os
5: import sys
6: import tempfile
7: import types
9: import pytest
13: from kaiyou import genclient, hwprofile, learn, vramwatch  # noqa: E402
16: Cfg
17: __init__
20: get
23: update
27: hw
35: profile
40: home
56: test_parsers
65: fake_torch
70: test_free_vram_per_vendor
87: test_nvidia_smi_and_rocm_smi_paths
92: run
103: test_plenty_of_memory_changes_nothing
108: test_unknown_memory_trusts_the_profile
114: test_nvidia_steps_down_in_order
127: test_float32_goes_to_fp16_first
133: test_smaller_size_comes_last_and_nothing_fits_gives_a_message
143: test_amd_intel_apple_use_the_same_ladder_with_their_limits
157: test_cpu_only_never_changes_anything
166: test_loaded_model_does_not_count_twice
172: test_watch_can_be_switched_off
180: test_oom_detection
184: test_not_oom
193: test_one_more_walks_down_and_ends
207: OomEngine
210: __init__
214: is_loaded
217: t2i
223: i2i
227: decode_full
230: unload
234: guarded
238: test_oom_retries_once_one_step_down_and_learns_it
255: test_second_oom_gives_a_clear_message_and_stops
264: test_other_errors_are_not_retried
265: Bad
266: t2i
275: test_check_before_the_run_steps_down_without_failing_first
285: test_nothing_fits_raises_before_running
292: test_unknown_reading_still_retries_on_a_real_oom
298: test_i2i_smaller_size_resizes_in_and_out
299: from PIL import Image
307: test_create_shows_the_notes_and_records_them_in_the_sidecar
308: from kaiyou import create
310: E
311: t2i
312: from PIL import Image
### kaiyou-app/tests/test_weapon_library.py (50)
1: from collections import Counter
2: from hashlib import sha256
3: from math import isfinite
5: import pytest
7: from kaiyou import skins, weapon_library
11: test_weapon_mesh_is_fully_uv_mapped
31: test_every_weapon_renders_a_distinct_shape_and_accepts_texture
### kaiyou-app/tests/test_web_failures.py (77)
1: import ssl
2: import urllib.error
3: from types import SimpleNamespace
4: from unittest.mock import Mock
6: from kaiyou import polite, webmind
9: test_expired_focus_certificate_is_visible_until_retry_succeeds
59: test_unchanged_page_clears_previous_failure
### kaiyou-app/tests/test_web_index.py (82)
1: import json
2: import os
3: from pathlib import Path
4: from threading import Event
5: from types import SimpleNamespace
7: import pytest
9: from kaiyou import absorb, web_index, webmind
10: from kaiyou.store import Store
14: service
24: _learn
30: test_refresh_indexes_in_batches_and_replaces_changed_sources
51: test_refresh_respects_pause_and_skips_ordinary_and_large_files
66: test_refresh_skips_linked_files_and_inbox_folders
### kaiyou-app/tests/test_webmind_inbox.py (18)
1: import json
2: from pathlib import Path
4: from kaiyou import webmind
7: test_web_inbox_keeps_longer_text_and_distinguishes_same_title_urls
### kaiyou-app/tests/test_webmind_learning.py (77)
1: import json
2: from types import SimpleNamespace
4: import pytest
6: from kaiyou import polite, webmind
10: cycle
23: test_in_flight_search_preserves_focus_change
28: fetch
47: test_invalid_search_body_and_unchanged_response_remain_retryable
### kaiyou-app/tests/test_windows_launchers.py (27)
1: from pathlib import Path
3: import pytest
18: test_windows_launcher_keeps_provider_management_out_of_the_batch_file
### kaiyou-app/tests/test_winplace.py (86)
2: import os
3: import sys
8: from kaiyou import winplace as wp  # noqa: E402
15: test_parse_geometry_negative_forms
24: test_on_screen_window_is_untouched
29: test_monitor_to_the_left_negative_x
38: test_monitor_above_negative_y
45: test_monitor_to_the_right_gone
53: test_title_bar_must_stay_reachable
63: test_window_larger_than_screen_is_fitted
70: test_missing_monitor_data_changes_nothing
75: test_pane_width_default_is_untouched
80: test_pane_width_limits
### kaiyou-app/tests/test_workers.py (107)
2: import os
4: import pytest
6: from kaiyou import hexstore, workers
9: FakeStore
10: __init__
13: list_items
17: FakeBrain
18: __init__
21: ideas
24: notes
27: todos
32: store
36: test_index_writes_one_record_with_an_author
48: test_gaps_lists_what_the_index_does_not_hold_yet
60: test_survey_counts_knowledge_and_the_shared_store
69: test_search_finds_a_topic_in_knowledge_and_the_shared_store
79: test_a_busy_owner_makes_the_worker_fail_without_writing
89: test_an_unknown_kind_is_refused
98: test_cancel_and_clear_keep_the_queue_bounded
### kaiyou-app/tests/test_workplan.py (137)
2: import time
4: import pytest
6: from kaiyou import workplan as W
9: Result
10: __init__
14: _wait
24: test_the_governor_waits_for_the_owner_battery_ram_and_cpu
34: test_a_plan_is_bounded_and_needs_at_least_one_step
41: test_a_plan_runs_its_steps_in_order_and_finishes
55: test_a_busy_machine_makes_the_plan_wait_not_fail
69: test_a_failed_step_fails_the_plan_and_says_why
80: test_stop_skips_what_is_left_and_pause_resume_holds_the_plan
84: slow_step
104: test_describe_names_the_plan_and_its_progress
111: test_a_step_with_a_device_holds_the_one_slice_while_it_runs
112: from kaiyou import hardware_layer as H
113: from kaiyou import hexstore, slices
119: run_step
### kaiyou-app/tests/test_worldtree.py (79)
2: import pytest
4: from kaiyou import worldtree as W
7: _feed
11: test_empty_profile_still_has_a_small_tree
18: test_tree_is_deterministic_for_the_same_activity
26: test_more_activity_grows_the_tree_and_stops_at_the_limit
35: test_counts_by_source_and_unknown_sources_are_tolerated
44: test_every_segment_is_drawable_and_leaves_have_positions
55: test_role_colour_uses_the_theme_and_never_invents_one
62: test_view_needs_a_display_but_the_data_does_not
63: import tkinter as tk
### kaiyou-app/tests/tk_test.py (23)
9: tk_available
12: import tkinter as tk

## kaiyou-app
### kaiyou-app/uninstall_kaiyou.bat (34)

## .
### package.py (164)
2: from pathlib import Path
3: from zipfile import ZipFile, ZIP_DEFLATED
4: import hashlib
5: from verify import check_archive_layout, check_suite_path
6: import os
7: import subprocess
8: import re
9: import sys
18: included
60: source_files
95: import posixpath
96: from urllib.parse import unquote
110: import json

## project-board
### project-board/board.js (201)
3: const statuses = { all: "All tasks", blocked: "Blocked", running: "Running", queued: "Queued", done: "Done" };
4: const statusOrder = Object.keys(statuses);
5: const filters = document.querySelector("#filters");
6: const list = document.querySelector("#tasks");
7: const search = document.querySelector("#search");
8: const owner = document.querySelector("#owner");
9: const clear = document.querySelector("#clear");
10: const emptyMessage = document.querySelector("#empty-message");
11: const refreshMessage = document.querySelector("#refresh-message");
12: const connection = document.querySelector("#connection");
13: const refreshButton = document.querySelector("#refresh");
14: const updated = document.querySelector("#updated");
15: const checked = document.querySelector("#checked");
16: const count = document.querySelector("#result-count");
17: const copyStatus = document.querySelector("#copy-status");
18: const handoff = document.querySelector("#handoff");
19: const handoffText = document.querySelector("#handoff-text");
20: const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
21: const refreshTimeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" });
22: const refreshDelay = 4000;
29: node
30: const element = document.createElement(tag);
36: displayTime
37: const time = node("time", formatter.format(new Date(value)));
42: updateOwners
43: const selected = owner.value;
44: const owners = new Set(tasks.map(task => task.owner));
46: const names = [...owners].sort((a, b) => a.localeCompare(b));
51: render
52: const focusId = document.activeElement?.dataset.copyId;
53: const query = search.value.trim().toLowerCase();
54: const matchingOwnerAndSearch = tasks.filter(task => (!owner.value || task.owner === owner.value)
57: const totals = new Map();
60: const filter = button.dataset.filter;
64: const matches = matchingOwnerAndSearch.filter(task => currentFilter === "all" || task.status === currentFilter);
65: const result = previousData === undefined ? "Waiting for board data" : `${matches.length} of ${tasks.length} tasks`;
71: const target = list.querySelector(`[data-copy-id="${CSS.escape(focusId)}"]`);
76: renderTask
77: const row = node("article", "", "task");
78: const content = node("div", "", "task-content");
79: const meta = node("div", "", "task-meta");
84: const status = node("span", statuses[task.status], "pill");
86: const copy = node("button", "Copy handoff", "button");
91: const actions = node("div", "", "task-actions");
98: const text = [
121: const button = node("button", label, "metric");
144: setConnection
149: renderSnapshot
150: const newest = tasks.reduce((latest, task) => task.updated > latest ? task.updated : latest, "");
162: const response = await fetch("/progress.json", { cache: "no-store", signal: AbortSignal.timeout(3000) });
164: const data = await response.text();
166: const board = JSON.parse(data);
168: const priorTasks = tasks;
169: const priorData = previousData;
186: const hasSnapshot = previousData !== undefined;
### project-board/board.py (258)
3: import argparse
4: from contextlib import contextmanager
5: from datetime import datetime, timezone
6: from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
7: import json
8: import os
9: from pathlib import Path
10: import re
11: import tempfile
12: import time
30: utc_now
34: validate
66: unique_keys
73: read_board
85: write_guard
91: import msvcrt
95: import fcntl
102: write_board
126: publish_overview
128: import html
129: field
156: change_task
180: BoardHandler
181: do_HEAD
184: do_GET
215: make_server
221: main
### project-board/monitor.py (131)
2: from datetime import datetime, timezone
3: import tkinter as tk
4: from tkinter import ttk
6: from board import PROGRESS, STATUSES, read_board
12: summarize
21: Monitor
22: __init__
64: refresh
85: render
102: update_detail
117: close
124: main
### project-board/test_board.py (149)
1: from concurrent.futures import ThreadPoolExecutor
2: import copy
3: import http.client
4: import json
5: from pathlib import Path
6: import tempfile
7: import threading
8: import unittest
9: from unittest.mock import patch
11: from board import change_task, make_server, publish_overview, read_board, validate, write_guard
20: BoardTest
21: setUp
27: test_update_and_invalid_update_leaves_snapshot_intact
38: test_invalid_display_text
47: test_deeply_nested_file_is_a_read_error
52: test_strict_schema_and_concurrent_writes
62: test_overview_keeps_task_text_in_one_table_row
78: test_overview_and_snapshot_stay_consistent_across_writers
82: wait_to_publish
107: test_running_cap_keeps_queue_and_history
117: test_local_http_routes
### project-board/test_monitor.py (45)
1: import unittest
2: from unittest.mock import Mock, patch
3: from monitor import Monitor, summarize
6: MonitorTest
7: test_summary_active_first_and_completed_filter
21: test_refresh_retries_and_preserves_last_successful_snapshot
### project-board/test_verify.py (134)
1: import hashlib
2: import importlib.util
3: from pathlib import Path
4: import tempfile
5: import unittest
12: VerifyTest
13: test_manifest_validation
35: test_packaged_tools_and_streamed_content
36: import shutil
37: import subprocess
38: import sys
39: from zipfile import ZipFile
78: test_reject_mixed_or_legacy_candidates
79: import pytest
80: from zipfile import ZipFile
94: test_reject_nested_workspaces_and_invalid_members
95: import pytest
96: from zipfile import ZipFile
115: test_packaging_refuses_embedded_git_checkout
116: import shutil
117: import subprocess
118: import sys

## .
### verify.py (128)
2: from pathlib import Path
3: import hashlib
4: import importlib
5: import re
6: import sys
16: verify_manifest
50: check_suite_path
59: check_archive_layout
91: main
93: from zipfile import BadZipFile, ZipFile
