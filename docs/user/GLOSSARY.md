# Glossary

| Term | Meaning in KaiYou |
| --- | --- |
| KaiYou | Desktop assistant and Python package `kaiyou`. `nova` remains for legacy imports and data filenames. |
| Hub | Desktop workspace opened through the profile picker or Live Command Center. |
| Profile | A local data directory containing a user's settings, conversations and learning records. |
| Provider | The interface for model calls, embedding, cancellation and model lifetime. Ollama is the current default adapter. |
| Nemotron | NVIDIA model family under consideration for reasoning. |
| NOCA | NVIDIA Open Computer Agent. Full NOCA is the planned interaction component. Live control is unavailable in this build. |
| Lite | KaiYou’s `/lite` selects a smaller local model. NOCA Lite is a separate optional integration candidate. |
| Review team | `/team` uses a shared model for bounded, read-only reviews. |
| Local workers | `/workers` inspects local sources without a model and records findings in HexStore. |
| Contributor agent | A development assistant following repository instructions. Application review roles do not inherit its access. |
| Embedding | A numerical representation for searching by meaning. The model and vector dimensions must match the index. |
| Blackhole and HexBin | The reference storage engine and its snapshot format under `kaiyou/engines/blackhole`. |
| HexStore | A separate, versioned record store used for shared results and references within a profile. |
| subYous | Older name for small background learning jobs such as web indexing and local ingestion. |
| Polite gating | Deferring background work for games, audio production, battery use or resource pressure. |
| Lease | A temporary allocation of a resource, such as access to the shared reasoning model. |
| Journal | Records supported changes. `/revert` can restore entries that have an undo path. |
| FL Companion | Optional music helper for FL Studio, also available from the Hub. |

## Creative tools and controls

- **Craft apps**: separately installed creative apps (FilmCraft video, PhotoCraft photo, LightCraft, VectorCraft, EffectCraft, AniCraft, DesignCraft, TextureCraft 3D painting, craft-launcher), Rust, MIT/Apache-2.0.
- **Skin Studio**: CS2 weapon-finish texture maker (`kaiyou/skins.py` engine, `skinstudio.py` window).
- **Draft-then-Refine**: the low-GPU image method in `create.py`.
- **Hardware profile**: cpu / low / mid / high, chosen from VRAM and RAM.
- **Command center**: Native /center tab for service activity and JSON worker reports.
- **Learn layer**: `kaiyou/learn.py`, remembers which options work on this PC.
