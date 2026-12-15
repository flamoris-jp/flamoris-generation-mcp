# flamoris-generation-mcp 2.0.0

**Breaking change for standalone YuE2 users.** This release embeds
[Generation Controller 2.0.0](https://github.com/flamoris-jp/flamoris-generation-controller/releases/tag/v2.0.0).
The `music-generate` template and standalone HTTP provider have been removed.
The 25 MCP tools and shared Studio HTTP API remain available.

- Use the [ComfyUI music profile](https://github.com/flamoris-jp/flamoris-generation-mcp/blob/v2.0.0/docs/YUE2_NATIVE_MUSIC.md)
  for `music-compose` and `music-native-generate`. SheetSage2 transcription is independent.
- Before upgrading, settle outstanding jobs and retrieve any provider-only outputs
  with the previous compatible release. Keep saved workflows, journals and archives.
  Unresolved legacy work retains its reservation. Old IDs remain visible without
  automatic conversion or replay. Locally materialized assets remain readable.
- Retire `FLAMORIS_YUE2_CONFIG` and the dedicated `FLAMORIS_YUE2_OUTPUT_ROOT` mount
  separately. Preserve existing media and `FLAMORIS_YUE2_COMFY_CONFIG`.
  A software update alone does not edit those settings or switch GPU runtimes.

The [Updater catalog](https://github.com/flamoris-jp/flamoris-generation-mcp/releases/download/v2.0.0/catalog.json)
covers Linux amd64 and arm64. Release checks include installation and an upgrade
from 1.6.1 with retained settings, mounts and data. Storage compatibility does
not restore execution of retired workflows.

<details>
<summary>Historical release notes through 1.6.1</summary>

# flamoris-generation-mcp 1.6.1

Embeds Controller 1.6.1 to fix SeedVR2/RIFE preflight with an empty native LoadVideo upload selector before managed input staging. The static single-select video-upload exception does not relax model choices, image declaration validation or remote/dynamic/multiselect rejection.

The same 25 external tools, Studio HTTP contract and shared job/unknown/no-replay behavior remain. Package and frozen Docker dependencies pin the same Controller source. Upgrade coverage uses the published 1.6.0 predecessor while retaining settings and data. Model/node enablement and actual GPU acceptance remain separate.

# flamoris-generation-mcp 1.6.0

Embeds Controller 1.6.0 for opt-in native ComfyUI YuE2 composition/music generation alongside LTX-Video, SeedVR2, RIFE and SeedVC. Retains the same 25 external MCP tools, shared authenticated internal HTTP authority, immutable inputs/assets and unknown/no-replay fences. Package and frozen Docker dependencies use the same reviewed Controller commit.

Existing schema-5 YuE2 and saved data/settings remain. Software delivery does not enable native models/nodes, switch GPU runtimes or attest real audio/video quality. Operator approval and joint GPU/browser acceptance remain separate.

# flamoris-generation-mcp 1.5.0

Matched four-profile ComfyUI release. LTX-Video, SeedVR2, RIFE and SeedVC integration; operator approval and live GPU acceptance remain separate.

# flamoris-generation-mcp 1.4.1

Pins the matched Controller for optional Speech Speaker CFG and KV Scale overrides through the existing recipe/HTTP/MCP authority. No public tool/schema expansion or new runtime activation. Existing no-reference/reference jobs, managed inputs and unknown/no-replay fences are retained.

# flamoris-generation-mcp 1.4.0

Pins Controller 1.4.0 for catalog-backed bounded Real-ESRGAN single-image enlargement.
Retains the same 25 external operations, internal HTTP authority and operator
settings/mounts on update. A checked Hub schema refresh exposes the new model kind.
Node/weight approval and shared input configuration are explicit operator steps;
an Updater software update does not enable them automatically. Includes a
read-only host probe that never prints credential environment fields.

# flamoris-generation-mcp 1.3.0

Pin Controller 1.3.0 for bounded silent MiniMax H3 I2V/FLF2V alongside Wan. Retain the same 25 tools, authenticated internal HTTP, one shared authority, managed-input leases and verified MP4 transfer. Exercise both model families through both adapters. Upgrade CI uses published 1.2.1. No automatic model downloads or node-policy edits; real GPU acceptance remains pending.

# flamoris-generation-mcp 1.2.1

Embed Controller 1.2.1 to accept the installed native SaveVideo V3 MP4/H.264 branch with fixed flat API keys. Keep 25 tools, shared authority, input leases, output verification and unknown/no-replay unchanged. Test both output schema forms through MCP and internal HTTP. Upgrade CI exercises the published 1.2.0 predecessor. Actual AnimeGen GPU acceptance remains pending; see [video integration](../docs/VIDEO.md).

# flamoris-generation-mcp 1.2.0

Embed Controller 1.2.0 for bounded Wan I2V/FLF2V declarations and verified MP4/H.264 delivery. Preserve the existing 25 tool schemas, shared HTTP/MCP authority, managed inputs, cancellation and unknown/no-replay. See [video integration and pending live acceptance](../docs/VIDEO.md). No production graph or model weights are bundled.

# flamoris-generation-mcp 1.1.1

Embed Controller 1.1.1 to accept ComfyUI V3 static COMBO options in declarative image graphs. Fixes Qwen reference-method registration observed during Controller #26 acceptance. Preserves 25 tools, existing configuration/data, shared authority and unknown/no-replay behavior. Studio 1.1.0 and the existing Hub catalog remain compatible.

</details>
