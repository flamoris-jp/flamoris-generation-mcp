# FLAMORIS Generation MCP

Version 2.12.2 fixes successful Files Dropbox exchange start receipts with a null error field, retaining the existing validation and configuration.

Version 2.12.1 fixes multi-chunk Files Dropbox export validation while retaining the Controller 2.10.1 pin and existing 30-tool contract.

Version 2.12.0 adds [opt-in direct Files Dropbox exchange](docs/FILES_EXCHANGE.md) for generated assets, using the existing private Files binary and exchange APIs. The matched external catalog has 30 tools; Controller 2.10.1 and existing operations remain unchanged. No raw media crosses MCP.

Version 2.11.1 embeds Controller 2.10.1 for a second explicit native YuE2 ComfyUI source revision. Existing external schemas and operator approvals are unchanged.

Version 2.11.0 embeds Controller 2.10.0 with optional internal Studio image training, SheetSage2 batch transcription, YuE2 composer and acoustic LoRA. The public tool surface is unchanged. See the Controller STUDIO_TRAINING guide before granting access.

Version 2.10.0 embeds Controller 2.9.0. Registered control-only txt2img definitions accept one optional catalog LoRA through the existing workflows.build parameters. Read the descriptor for the limit.

Version 2.9.0 adds [LoRA continuation](docs/LORA_TRAINING.md#continuing-from-registered-weights) from a verified parent with separate additional and cumulative steps. Fresh training remains the default.

Version 2.8.0 adds 768 and 1024 px [LoRA training](docs/LORA_TRAINING.md#training-resolution). The default stays 256 px. Both previews stay 512 px.

Version 2.7.0 adds [opt-in direct Files import](docs/LORA_TRAINING.md#direct-files-import-270) for up to 32 pinned images using the existing Controller 2.6.0. Refresh the paired Hub catalog.

Version 2.6.0 expands [LoRA training](docs/LORA_TRAINING.md) to 32 sources, 32 crops total, 256 or 512 px and up to 480 steps. Existing defaults are unchanged.

Version 2.5.0 adds [operator-authorized LoRA listing and registration](docs/LORA_TRAINING.md#opt-in-registration-250). Disabled by default.

Version 2.4.0 supports [LoRA training from multiple Files images](docs/LORA_TRAINING.md) with an optional client helper.

Version 2.3.0 embeds Controller 2.3.0 for [optional LoRA sheet training](docs/LORA_TRAINING.md).

Version 2.2.5 embeds Controller 2.2.5 and supports [opt-in Google image and video generation](docs/NANO_BANANA.md). Both routes are disabled until configured.

**2.0.0 removes standalone YuE2 execution.** See [upgrade guidance](docs/UPDATER.md)
and [retained data](docs/LEGACY_RETIREMENT.md) before updating. ComfyUI composition
and music generation retain their schema-15 recipes and use the existing generation tools.

Version 1.6.1 fixes empty native LoadVideo selectors in the fixed SeedVR2/RIFE preflight through the matched Controller. Existing tools and Studio contracts remain compatible.

Version 1.6.0 embeds native ComfyUI YuE2 composition/music alongside LTX, SeedVR2, RIFE and SeedVC through the existing generation tools. See [native YuE2](docs/YUE2_NATIVE_MUSIC.md). Operator enablement and real GPU/browser acceptance remain separate.

Version 1.4.0 adds [bounded Real-ESRGAN single-image enlargement](docs/IMAGE_UPSCALE.md)
through the pinned Controller and existing 25 operations. Operator node/weight
approval and shared managed inputs remain explicit configuration requirements.

Controller #26 adds [declarative image ComfyWorkFlow registration](https://github.com/flamoris-jp/flamoris-generation-controller/blob/main/docs/DECLARED_COMFY.md) with installed-node validation and descriptor-driven Studio Image controls. Controller / Generation MCP 1.1.1 fix ComfyUI V3 static COMBO choices; Studio 1.1.0 and the matched Hub catalog remain compatible. See [the single-image contract](docs/IMAGE_UPSCALE.md) for its model/size/validation bounds. Deployment and photographic-quality records are environment-owned.

Version 1.2.1 embeds [bounded Wan I2V/FLF2V video](docs/VIDEO.md) through the same 25-tool facade. Version 1.2.1 adds compatibility with native SaveVideo V3 metadata. Source tests do not establish any deployment's graph registration, model availability or GPU results.

External MCP facade for FLAMORIS generation capabilities. Part of
[FLAMORIS AI](https://github.com/flamoris-jp/flamoris-ai).

## Implemented cleanup

[AI #18](https://github.com/flamoris-jp/flamoris-ai/issues/18) and
[Generation #67](https://github.com/flamoris-jp/flamoris-generation-mcp/issues/67)
authorize deletion of the mistakenly added custom ComfyWorkFlow subsystem.
Registration/versioning, automatic graph qualification, v3 composition and
Generation-to-Runtime delegation were removed. Nothing is migrated or recreated
in Generation Controller. The retained domain is now extracted into its MCP-free package; the deleted subsystem is not copied.

Original bounded builtin Image recipes and opt-in Irodori, ComfyUI YuE2 and
SheetSage2 recipes remain in the pinned Controller package. The standalone YuE2
provider has been retired. See [Music profiles](docs/MUSIC_PROVIDERS.md) for the
current templates and archive handling. This facade constructs
one Controller runtime and calls its ordinary typed contract. Studio calls the
authenticated non-MCP HTTP API hosted on the same listener. Both paths share jobs,
inputs, assets and one reservation. Source contracts and CI are documented here; environment-specific acceptance
is maintained in private operating records.

Read [retirement and retained data](docs/LEGACY_RETIREMENT.md) before any operational
upgrade. Source cleanup performs no deployment, provider call, DB/data deletion,
credential change or runtime switch.

## Retained external contracts

Controller #6 adds a separate bounded checkpoint profile through `comfy.register`
and `comfy.get`: immutable txt2img/img2img API-format graphs, managed initial
images and schema 7 recipes. The subsequent [production reference profiles](docs/COMFY_REGISTRATION.md) add reviewed IPAdapter appearance/style, prepared-map ControlNet and multiple image roles using schema 8. This is static validation, with live readiness
unverified. Retired schema 2/3, v3 and unreviewed custom-node graphs remain unavailable.
The external catalog now has 29 tools. See [reference registration](docs/COMFY_REGISTRATION.md).

| Tool family | Current responsibility |
| --- | --- |
| `system.health`, `capabilities.list/get`, `models.list/get` | Configured metadata and bounded status; not production qualification |
| `workflows.list/build/save` | Original builtin Image and enabled native parameter recipes |
| `jobs.submit/status/result/cancel` | One admitted job authority, durable reservations, truthful uncertainty |
| `assets.list/get/delete`, `assets.prepare/read` | Safe metadata, bounded content retrieval, managed-copy deletion |
| `inputs.create/get/delete`, `inputs.upload.begin/write/finish` | Immutable snapshots, bounded uploads and in-use/retention guards |

`workflows.register`, `workflows.verify` and every `workflows.v3.*` tool are
retired. `definition_digest` is supported for the new registered profile; old
definition-version/readiness arguments cannot enable retired qualification or
versioning and reject unsupported use explicitly. Saved schema-2/3 recipes remain on disk and discoverable but cannot
execute or be rewritten through save. No unknown custom template falls back to a
builtin recipe. Retained custom in-flight debt stays reserved as unknown and is
never replayed by the new package.

## Names and ownership

`ComfyWorkFlow` is ComfyUI graph/API-format JSON. ComfyUI executes its nodes; the
builtin builder constructs JSON. Runtime `ExecuteFlow` and compiled `ExecutionPlan`
are distinct and do not own graph building. Non-ComfyUI recipes are not graphs.
Existing literals such as `workflows.*`, `WorkflowStore`, `workflow_id` and
`FLAMORIS_WORKFLOW_DIR` remain compatible. A built `workflow_id` is a recipe handle,
not a definition ID. GPU Node Manager retains host-wide lifecycle authority.

One Controller authority handles all retained providers. A lifetime output-root
lock rejects another Controller process before construction/recovery; it does not
constrain old pre-lock binaries or coordinate different roots/hosts. Provider
absence, static validity and live qualification are different. No implicit model
download, GPU switch, arbitrary URL/path, raw graph submission or provider fallback.
Missing provider history does not prove uncertain work stopped. Output metadata,
binary materialization and provider-original retention remain separate operations.

## Install and configuration

Python 3.11+ and Linux/POSIX filesystem semantics are required. Development checks
need no GPU, weights or live provider:

```sh
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
pytest
python -m build
```

The default entrypoint is stdio; explicit HTTP uses `flamoris-generation-mcp
--transport streamable-http`. HTTP still needs an operator-controlled authenticated
network boundary; Host/Origin checks do not grant user access. Studio independently
scopes every user job/input/asset reference.

The internal API is POST `/api/v1/generation/{operation}` on the same HTTP
listener. Configure a private `FLAMORIS_CONTROLLER_TOKEN` (32–512 printable ASCII
characters); unset means internal operations are unavailable. Studio sets the exact
API base as `STUDIO_GENERATION_ENDPOINT`, the same service secret as
`STUDIO_GENERATION_TOKEN`, and an empty `STUDIO_GENERATION_NAMESPACE`. This is
separate from external MCP/Hub ingress credentials and signed provenance. The
service credential grants a trusted backend the bounded operation surface; Studio
retains user authorization. No MCP fallback or automatic uncertain-submit retry.
See [Controller API](https://github.com/flamoris-jp/flamoris-generation-controller/blob/main/docs/API.md).

`FLAMORIS_MODEL_ROOT`, `FLAMORIS_WORKFLOW_DIR`, `FLAMORIS_OUTPUT_DIR` and
`FLAMORIS_COMFYUI_URL` retain their existing meanings. Docker retains models,
recipes and outputs; obsolete definition/attestation mounts and environment defaults
were removed without deleting host data. Retired feature flags/configuration no
longer enable any source or tool. Exact installed schemas and Hub static catalogs
must match before a separately authorized rollout. Domain/provider tests now live
with Controller; facade and mixed ingress tests remain here. The retained
`python -m flamoris_generation_mcp.retention` command delegates to Controller.
Drain/reconcile and stop any previous owner before upgrading; preserve all active
journals and never delete the lifetime lock while a Controller is alive.

## Retained references

- [Managed inputs](docs/MANAGED_INPUTS.md), [asset transfers](docs/ASSET_TRANSFER.md)
  and [external provenance](docs/EXTERNAL_PROVENANCE.md)
- [Resident Irodori HTTP transport](https://github.com/flamoris-jp/flamoris-generation-controller/blob/main/docs/IRODORI_HTTP.md), [Irodori CLI](docs/IRODORI_PROVIDER.md), [Music](docs/MUSIC_PROVIDERS.md)
  and [SheetSage2](docs/SHEETSAGE2.md)
- [Removed source, historical contracts and reconciliation](docs/LEGACY_RETIREMENT.md)

Historical design documents are marked superseded. They preserve old evidence;
they do not authorize restoring the rejected subsystem. Normal tests/package/CI
are separate from live host/provider qualification and deployment acceptance.

## 日本語

誤って追加した独自ComfyWorkFlowの登録・検証・v3構成・Runtime橋渡しを削除しました。
元のImageテンプレートとnative provider recipe、入力・資産・未確定予約の保護は維持します。
削除済みの独自機能は再作成していません。残る生成処理はControllerへ移し、StudioのHTTP入口と外部MCP入口が同じ実行予約を使います。実機切替・保存データの削除は行っていません。
その後、別の限定profileとして標準checkpointのtxt2img／img2img登録と管理参照画像を実装し、mainへマージしました。外部toolは25件です。旧schema 2/3・v3や任意custom nodeは対象外で、特定の環境での実行状態は本書から判定しません。

## License and support

Code/docs are [Apache-2.0](LICENSE) unless otherwise stated. Provider/model/data/media
terms remain separate. FLAMORIS is provided as-is without guaranteed individual support.

## Updater installation

Before filling the form, read [input values and post-install setup](docs/FIRST_SETUP.md) for each field's purpose, value source, generation behavior and remaining app configuration.

See [repository-owned distribution](docs/UPDATER.md) for release 2.4.0, its catalog and post-install configuration. Publication and actual-host acceptance remain separately verified.

Reference speech accepts a managed WAV through the existing upload/build/job tools; see [managed input limits](docs/MANAGED_INPUTS.md#reference-wav-uploads).

### Studio shared media

The optional studio.media action requires verified external provenance, a dedicated
FLAMORIS_STUDIO_MEDIA_TOKEN and fixed HTTPS FLAMORIS_STUDIO_MEDIA_ORIGIN matching
the private Studio endpoint. Use the paired Hub template and Studio media guide.
Keep this credential separate from Controller, Files and public client credentials.
Studio alone authorizes its own media requests and paid jobs. Direct image import uses a separate Files grant and credential.

### Google job monitoring

Embed Controller 2.2.5. Monitor Google jobs independently of client polling. Use jobs.status with recent[:state[:provider]] for signed job discovery. No new tools, no paid resubmission. See the [recovery procedure](https://github.com/flamoris-jp/flamoris-generation-controller/blob/v2.2.5/docs/NANO_BANANA.md#monitoring-and-reconciliation) before reconciling a submission.
