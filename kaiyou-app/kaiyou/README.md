# KaiYou application package

The Hub starts through `profiles.py` and `live_center.py`. The classic window starts in `app.py`.
`service.py` connects a profile to commands, model calls and the indexed knowledge store.
The UI consumes events from that service. Worker results, preferences and learning records belong to the selected profile.
The default chat adapter still uses Ollama. The [architecture](../../docs/architecture/ARCHITECTURE.md) distinguishes this path from the planned independent provider and full NOCA execution.
Use the [module reference](../../docs/development/MODULE_REFERENCE.md) to trace a change to its tests.

[Desktop UI](ui/README.md) · [Blackhole engine](engines/blackhole/README.md) · [User guide](../README.md)
