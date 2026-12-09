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

## CI and validation scope

Synthetic tests cover both model filenames, reviewed approval hashes, policy and
catalog rejection, input bounds/aspect, one verified RGB PNG, durable receipts,
restart identity and unknown/no-replay. Facade tests exercise the same Controller
through MCP and authenticated internal HTTP. The operator helper has separate
synthetic rollback and acknowledgement-loss tests; no GPU or weights are needed.

These tests do not certify any host, installed loader, Studio browser flow or
photographic texture. Record deployment-specific nodes/models/permissions and
actual output evidence in private operating documentation. Assess successful
processing and preservation of feathers, snow, mist and grain independently.
No automatic attestation, require_ready=true qualification, video, SeedVR2,
RIFE or LTX path is introduced by this source slice.
