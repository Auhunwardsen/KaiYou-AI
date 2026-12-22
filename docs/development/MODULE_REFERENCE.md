# Module reference

Start with `python dev/agent_scope.py` from the root and provide planned paths. Use this guide to trace a behavior to its implementation and a focused test. Paths in the table are relative to [the app package](../../kaiyou-app/kaiyou) and [its tests](../../kaiyou-app/tests). For individual symbols see the [source map](../../.audit/repo-map.md).

| Behavior | Read in this order | Start verification with |
| --- | --- | --- |
| Choose a profile and open the Hub | `profiles.py`, `live_center.py`, `hub.py` | `test_profiles.py`, `test_hub_menu.py` |
| Display a streaming answer | `gui.py`, `ui/event_pump.py`, `ui/transcript.py` | `test_ui_window.py`, `test_transcript.py` |
| Route a request | `service.py`, `commands.py`, `capabilities.py` | `test_capabilities.py` and the command inventory |
| Use the configured model | `config.py`, `model_setup.py`, `inference.py`, `llm.py` | `test_owned.py` checks injected provider lifetime |
| Retrieve indexed knowledge | `brain.py`, `store.py`, `brief.py` | `test_markdown_import.py`, `test_answer_sources.py` |
| Recall preferences and outcomes | `preferences.py`, `learn.py` | `test_preferences.py`, `test_learning_storage.py` |
| Run a review | `agent_runtime/chat.py`, `engine.py`, `pool.py`, `gateway.py` | `test_agent_chat.py`, `test_agent_runtime_engine.py` |
| Save shared records | `agent_runtime/neural.py`, `hexstore.py` | `test_neural.py`, `test_hexstore.py` |
| Index approved web sources | `webmind.py`, `bandwidth.py`, `web_index.py` | `test_learning_transport.py`, `test_web_index.py` |
| Schedule compute | `hardware_layer.py`, `compute_fabric.py`, `virtual_compute.py` | `test_hardware_layer.py`, `test_compute_fabric.py` |
| Manage generation | `jobs.py`, `job_panel.py`, `genclient.py`, `genworker.py` | `test_job_panel.py`, `test_genworker.py` |
| Estimate and render video | `video_plan.py` for estimates, `videogen.py` for generation | `test_video_plan.py` |
| Render a skin preview | `skinstudio.py`, `skins.py` | `test_skins.py` and the [raster pilot](../../dev/evaluations/raster/README.md) |
| Exchange project assets | `shared_contracts.py` | `test_shared_contracts.py` |
| Integrate FL Companion | `server.py` and [companion.pyw](../../fl-companion/companion.pyw) | `test_fl_companion.py` |

## Find related code

Run `python dev/feature_map.py` from the repository root to inspect commands, UI routes and handlers. Use `python dev/module_map.py` for imports and possible duplicate functions. These reports require review because dynamic calls and user workflows can cross module boundaries.

[Testing instructions](HOW_TO_WORK.md) · [Storage layout](../architecture/LEARNING_STORAGE.md) · [Shared contracts](../architecture/SHARED_CONTRACTS.md) · [Subsystem ownership](STRUCTURE.md)
