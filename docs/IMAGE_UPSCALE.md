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
