# Real-ESRGAN single-image enlargement

Generation MCP 1.4.0 pins the Controller implementation of
[bounded image enlargement](https://github.com/flamoris-jp/flamoris-generation-controller/blob/af03e083cb3084937350e951a21bc48888841f5d/docs/IMAGE_UPSCALE.md).
It adds no MCP tool or second execution authority. The ordinary `models.list`
kind now includes `upscale_model`; refresh Hub's checked catalog to expose the
matched argument schema. Existing declaration v1 / recipe 10 and Studio metadata
schema 3 are unchanged.

Use the Controller's independent examples for RealESRGAN_x4plus and
realesr-animevideov3. Models must be in the ordinary read-only model catalog and
available to the installed UpscaleModelLoader, with reviewed SHA-256/scale in
`FLAMORIS_IMAGE_UPSCALE_MODELS` and explicit operator node policy. Existing shared
managed image input storage must be mounted and ready.

The Updater's update intentionally preserves existing environment bytes, tokens,
mounts, inputs/outputs and runtime bindings. New install settings/defaults are
not a migration of existing live configuration. Do not smuggle a configuration
or mount change into the software release. Use the authorized operator host
configuration path and keep the Updater's recorded bindings consistent.

Before changing settings, run the read-only host probe on the generation host:

```sh
python3 scripts/image_upscale_host_probe.py
```

It prints selected non-secret settings, mounts, local target-model SHA-256 values
and relevant installed-node interface metadata. It does not load weights,
register a graph, modify configuration or start a JOB. A matching filename and
local hash do not prove ComfyUI reads the same file: inspect its configured model
roots/order and node source version separately. These observations and the
operator's review establish the explicit configuration delta.

After deployment/configuration, register through comfy.register/get, upload an
opaque managed RGB input, build and submit once through existing operations.
Check one completely decoded PNG, exact dimensions and output SHA. Successful
processing does not imply that photographic feathers/snow/mist retain their
texture. Real GPU support, visual acceptance and video support are separate.

## Reviewed operator helper

After inspecting the actual runtime and model roots, a trusted operator may use
`scripts/configure_image_upscale_host.py` for this two-model 1.4.0 slice.
Its required absolute arguments are `--model-source`, `--catalog-root` and
`--environment-file`. The default is a read-only plan; `--apply` is an explicit
host-administration action, not an MCP operation or a model installer.

It verifies the two reviewed hashes, copies into the already-bound catalog and
retains original ComfyUI files before referencing the same model files. It unions
the three new classes into existing policy and updates the two approvals without
printing credentials. Docker Env changes require recreation, not merely restart.
The helper preserves the immutable image and complete runtime configuration,
stops the original before starting its replacement, keeps private backups and
checks authenticated domain readiness and catalog visibility. Active/unknown
reservations block automatic rollback; lost create/rename acknowledgements are
inspected rather than blindly replayed. It does not alter Updater journals,
download models, activate GPU runtimes or submit inference.

`GET /healthz` is liveness only. Domain readiness is the authenticated
`system.health` operation. Keep the private input-copy namespace Generation-owned
without group/other write access; do not reset root identities, locks or journals
to clear an ownership refusal. Operator host paths, permissions and dated
backup/executable identities belong in the deployment's private runbook.

## Observed acceptance — 2026-12-10

Generation MCP / Controller 1.4.0 was deployed with explicit node/weight approvals
and ready shared managed inputs. The two example declarations were registered
through the existing facade. With synthetic opaque RGB PNG inputs:

| Model | Small x4 | 1080p |
| --- | --- | --- |
| RealESRGAN_x4plus.pth | 128×72 → 512×288, completed | 640×360 → 1920×1080, completed |
| realesr-animevideov3.pth | 128×72 → 512×288, completed | 640×360 → 1920×1080, completed |

All four JOBs returned `result_validation=passed`, exactly one decoded RGB PNG
at the requested size, and a SHA-256 after managed materialization. One small
asset was independently retrieved, hash-checked and completely decoded. Invalid
width, a model outside the declared choices, and a mismatched definition digest
were rejected at build without submitting JOBs. Final domain observation was
idle with no active JOB and an empty provider queue.

Both real descriptors passed Studio's existing source normalizer as recipe 10
with an ordinary `upscale_model` model binding and a managed image role. This
does not certify a live Studio browser/ownership/settings-reuse flow.
No deliberate model corruption, additional post-acceptance restart/recovery or
fault injection was performed as acceptance testing. Source CI covers those negative/recovery contracts.

The synthetic fixture is technical evidence only; preservation of photographic
feathers, snow, mist, gradients and grain remains unevaluated. Compare the same
permitted input/target with Lanczos and both models separately. This receipt
does not change descriptor readiness from `validated / installed_object_info`,
create automatic attestation or enable `require_ready=true`. It certifies no
video, SeedVR2, RIFE or LTX path. Production media and backups were retained.

Cross-repository status is recorded in
[AI progress §4.22](https://github.com/flamoris-jp/flamoris-ai/blob/main/PROGRESS.md#422-real-esrgan単画像拡大の実装導入実機確認--2026-12-10).
