# LoRA continuation, 2.9.0

Signed callers with registration permission can explicitly publish a parent alias and continue the same checkpoint and rank. See [procedure](docs/LORA_TRAINING.md#continuing-from-registered-weights). Synthetic coverage and installed-node acceptance are separate.

# LoRA training resolution, 2.8.0

[Generation MCP #122](https://github.com/flamoris-jp/flamoris-generation-mcp/issues/122)
extends the bounded profile to 768 and 1024 px. See the
[comparison procedure](docs/LORA_TRAINING.md#training-resolution).
Device capacity and image quality require separate evaluation.

# Direct Files import, 2.7.0

[Generation MCP #120](https://github.com/flamoris-jp/flamoris-generation-mcp/issues/120) adds an external input adapter. See [operator setup](docs/LORA_TRAINING.md#direct-files-import-270). Deployment acceptance is separate.

# LoRA training limits, 2.6.0

[Generation MCP #117](https://github.com/flamoris-jp/flamoris-generation-mcp/issues/117)
expands the existing opt-in profile. See [limits and staged acceptance](docs/LORA_TRAINING.md#extended-profile-in-260).
Synthetic coverage is separate from device qualification.

# Speech speaker guidance — 2026-12-10

Pins the matched Controller for optional Speech Speaker CFG and KV Scale overrides through the existing recipe/HTTP/MCP authority. No public tool/schema expansion or new runtime activation. Existing no-reference/reference jobs, managed inputs and unknown/no-replay fences are retained.

Tracking: [Studio #111](https://github.com/flamoris-jp/flamoris-studio/issues/111). Source/PR preparation only; publication and live acceptance remain separate.

# Generation MCP source progress

This page records portable implementation and CI. Installed versions, private
configuration, runtime availability, real JOBs and visual/listening receipts
belong in deployment-owned private operating records.

## Source milestones

| Version / source | Implemented contract | Source verification |
| --- | --- | --- |
| 1.4.0 / Controller #38, Generation #95 | Ordinary upscale_model catalog; bounded Real-ESRGAN single-image declarations, reviewed model hashes and verified PNG publication | Controller domain tests and mixed MCP/internal-HTTP facade tests; no additional external operations |
| Generation #96 | Explicit operator helper preserving an existing 1.4.0 image/runtime configuration, backups and active/unknown fences | 14 synthetic tests for refusal before mutation, rollback and lost create/rename acknowledgement |
| 1.3.0 | Silent MiniMax H3 declaration/profile through the same authority | Synthetic Wan/H3 adapter tests and native/legacy output schemas |
| 1.2.1 | Native SaveVideo V3 MP4/H.264 compatibility while retaining legacy graph identity | Synthetic installed-schema fixtures and bounded encoded video tests |
| 1.2.0 | Bounded Wan I2V/FLF2V, schema-11 recipes and verified MP4 delivery | Synthetic MCP/HTTP registration, managed inputs, shared admission and output transfer |
| 1.1.1 | Static ComfyUI V3 COMBO/options support | Rejection of remote/dynamic/multiselect inputs and unavailable choices |
| 1.1.0 | Optional image declaration forwarded to the pinned Controller | Register/get/upload and shared MCP/HTTP execution/content contracts |
| 1.0.10 | Matched automatic speech duration metadata | Omitted/null automatic duration; retained numeric recipes remain fixed |
| 1.0.9 | Resident speech timeout and offline-recovery distribution | Immutable component pins, predecessor-upgrade CI and retained settings |
| 1.0.5 | Internal-only external-job discovery with one Controller | Provenance-bound metadata and owned result retrieval |
| Generation #74 | Repository-owned Updater entry/packaging | [CI 37766397836](https://github.com/flamoris-jp/flamoris-generation-mcp/actions/runs/37766397836): 196 tests, lint, packaging, installed wheel and Docker at that historical source checkpoint |

Version rows describe source history, not the currently installed version on a
host. Current dependency pins are in pyproject.toml and docker-requirements.txt;
catalog compatibility is in release/install-recipe.json.

## CI and evidence

Python CI runs the facade/ingress tests, lint/format, package builds, installed
wheel smoke and Docker smoke without live model services. Release CI separately
builds the declared architectures and exercises disposable Updater installation
and predecessor upgrades. Source completion, artifact publication and deployment
are distinct; no source result proves a particular model or runtime is available.

## Portable boundaries

Keep the existing 25-operation surface and one hosted Controller shared with
internal HTTP. Preserve immutable managed inputs, exact provenance, retained
storage, scoped cancellation and unknown/no-replay. The facade does not install
models, switch GPUs, create another JobStore or qualify arbitrary graphs.

See [updater distribution](docs/UPDATER.md), [single-image enlargement](docs/IMAGE_UPSCALE.md),
[video contracts](docs/VIDEO.md) and the owning Controller specifications.
