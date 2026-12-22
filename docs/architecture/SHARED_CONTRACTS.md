# Shared suite contracts

**Current scope.** Schema validation and fixture exchange are available. [T-47](../../TODO.md) still requires two live applications, duplicate delivery checks and recovery after interruption. A valid message alone does not prove the consumer opened the intended file.

The standard-library module [kaiyou.shared_contracts](../../kaiyou-app/kaiyou/shared_contracts.py) validates JSON objects exchanged by local desktop applications. The v1 wire objects have these fields.

| Object | Fields |
| --- | --- |
| Application descriptor | `schema_version`, `id`, `api_versions`, `capabilities` |
| Project manifest | `schema_version`, `id`, `title`, `assets` |
| Asset record | `id`, `kind`, `path`, `provenance` |
| Asset provenance | `application`, `operation` |
| Registration event | `schema_version`, `id`, `type`, `project_id`, `source`, `asset_id` |

Applications advertise descriptors before an exchange. API versions are positive integers and peers select the highest shared version with `negotiate_api`. Document schema versions independently identify each wire shape. All v1 objects require their listed fields. IDs, asset types, operations, and capability names use lowercase ASCII letters, digits, periods, underscores, and hyphens, and start with a letter or digit.

A producer records the originating app and operation, then publishes a manifest containing the new record before sending an `asset.registered` notification. The consumer uses `resolve_asset_event` to check the event's project, asset, and source against that manifest. The event ID lets the transport identify repeat deliveries. `ContractError` exposes a field and reason for invalid or incompatible data.

Asset paths are slash-delimited and relative to a project root. The registry requires unique asset IDs and case-insensitive paths. Before opening a file, the consumer resolves the path against its chosen root and checks that the result stays within that root, including symlinks.

These definitions cover the exchange boundary. Existing formats keep their own readers. App discovery, durable delivery, workflow execution, and transaction recovery belong to the apps or their transport. The interoperability test exchanges a MIDI record using FL Companion and KaiYou descriptors. Live app adoption remains part of the shared infrastructure roadmap.

## Planned Game Maker exchange

T-58 and T-59 need more detail than the v1 fields above. Before extending the contract, test an asset record and a separate versioned description of its source, usage rights, content digest, generator settings, units, scale, dependencies, approved revision and intended Unreal destination. Keep project identity and permission checks outside content-based reuse. A digest match alone grants no access.

For the first trial use a mesh, its material, an interaction sound and a visual effect. Resolve each dependency in a disposable project. Repeat the import, update only the material, interrupt a later import and recover the previous approved scene. Preserve user edits and report missing or stale inputs. Test v1 readers separately before changing any wire format.
