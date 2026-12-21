# LoRA sheet training over Generation MCP

This optional profile uses the existing external MCP tools and the same exclusive
Controller job slot as image generation. Enable only for trusted callers with
training rights. Each submission can spend GPU time and leave persistent weights.
Internal Studio submission of training recipes is rejected.

## Operator setup

Keep the existing managed ComfyUI input mount and model catalog. Merge the following
reviewed classes into FLAMORIS_DECLARED_COMFY_NODES (JSON array). Default policy
does not enable training. Review installed implementations before granting access.
Adding general image nodes can also enable their ordinary declared-graph uses.

```json
["CheckpointLoaderSimple","LoadImage","ImageCrop","ImageScale","VAEEncode",
 "CLIPTextEncode","LatentBatch","ConditioningCombine","TrainLoraNode","SaveLoRA",
 "LoraModelLoader","EmptyLatentImage","KSampler","VAEDecode","ImageBatch","SaveImage"]
```

Use a compatible checkpoint with CLIP and VAE and a BF16-capable runtime.
Allow space for weights in ComfyUI output. No automatic deletion, model
installation, activation or promotion is performed.

## Example with synthetic parameters

Use [direct Files import](#direct-files-import-270) or inputs.upload.begin/write/finish
for 1–32 managed PNG, JPEG or WebP images (up to 8 MiB each, 128 MiB total). Each crop has a one-based source number.
Omitting source selects 1. Use consecutive numbers with at least one crop per
image. Bind 1 to sheet, then use sheet2 through sheet32 in source order. Each source
is decoded and checked against its own crop coordinates before submitting.
Previously registered single- and multi-sheet definitions still work without changes.
Call comfy.register with this example after substituting an installed checkpoint.
Definitions include captions and are shared. Do not put secrets in them.

```json
{
  "name": "LoRA training sample",
  "declaration": {"profile":"lora-sheet-v1"},
  "graph": {
    "checkpoint":"example.safetensors",
    "crops":[
      {"source":1,"x":0,"y":0,"side":256,"caption":"sample_id, portrait, neutral"},
      {"source":2,"x":16,"y":0,"side":256,"caption":"sample_id, portrait, smiling"}
    ],
    "preview":"sample_id, portrait, looking away",
    "seed":42, "rank":2, "steps":96, "resolution":256
  }
}
```

Supply a total of 1–32 square crops in source pixels, each side 32–2048, inside the image.
Use plain captions and preview text up to 512 characters without slash, backslash,
colon or leading dollar. The example shows defaults for seed (unsigned 32-bit),
rank (1–4), steps (1–480) and resolution (256 by default). Training uses AdamW, learning rate 0.0001,
batch 1, checkpointing and offloading. By default each run starts from the checkpoint.

Call workflows.build with template set to the returned id and parameters
`{"sheet":"<first managed input ID>","sheet2":"<second managed input ID>"}`. Check the graph, then call jobs.submit once with
workflow_id. Poll jobs.status with job_id. Use jobs.cancel only for that job.
An uncertain submission must be reconciled, never automatically resubmitted.

After completion jobs.result materializes two 512 px previews in order (base then
adapted, same seed) and returns lora.output relative to ComfyUI output,
bytes, sha256, pairs, sources, crops, resolution, rank, steps and seed. The first save is expected under
`flamoris-lora/<job_id>/adapter_<total_steps>_steps_00001_.safetensors`.
Receipt verification streams at most 256 MiB, checks BF16 layout and paired ranks,
and does not load tensors or measure training quality. A missing or incompatible
weight file can fail result retrieval after execution. Inspect the existing output
and retry retrieval only. Preview assets remain accessible through assets.list/get.

## Continuing from registered weights

Controller 2.8.0 and Generation MCP 2.9.0 support an optional
`graph.existing_lora` in `lora-sheet-v1`. Omit it to keep the previous
fresh start. Continuation initializes adapters from weights, with a new
optimizer. It does not restore optimizer state or a training data cursor.

1. Use the same signed identity with an explicit registration grant.
   Find the parent in `loras.list` and verify the full digest, checkpoint
   and rank against the intended training receipt.
2. Call `loras.register` with that job ID, SHA-256 and the returned
   `continuation_name` as `model_name`. This explicitly publishes a
   separate shared copy from the original archived output, using the
   usual verified, no-overwrite operation. Allow space for another
   weight file. The original catalog name and its registration stay
   intact. The list's `registered` and `model_name` describe the regular
   registration. For the continuation copy check the registration
   response's `ready`, which checks TrainLoraNode's selector.
3. Use that exact alias, the same checkpoint and rank, and **additional**
   steps (1–480). For example, using a synthetic receipt row and the
   previous registration example, prepare the following requests in order.

```python
alias = row["continuation_name"]
publish = dict(job_id=row["job_id"], sha256=row["sha256"], model_name=alias)
# Only after loras.register(**publish) returns ready:
child = {
    **registration,
    "name": "Portrait continuation",
    "graph": {
        **registration["graph"],
        "checkpoint": row["checkpoint"],
        "rank": row["rank"],
        "existing_lora": alias,
        "steps": 4,
    },
}
```

4. Register, build with current input IDs, and submit once. The alias is
   immutable within the definition. Registration and submission each
   recheck the caller's grant, parent receipt, model selector, checkpoint,
   rank, layout and full file digest. Anonymous and internal requests
   cannot continue training. Never fall back to training from scratch.
5. Verify `jobs.result.lora`. For a parent with 480 steps and 4 new steps,
   `steps` is 4 and `total_steps` is 484. Check `parent_job_id`,
   `existing_lora`, the output name and digest. The two previews are still
   the base and the new adapter. Publish the child explicitly under a new
   regular name only after evaluation.

TrainLoraNode reads prior steps from the filename before `_steps_` and
returns a cumulative step count to SaveLoRA. The generated name encodes
the receipt ID, prior total and a digest prefix. A matching filename alone
never authorizes training. Confirm this behavior on the installed nodes
with a short trial. If the selector or output name differs, stop and
inspect the existing job without resubmitting.

## Extended profile in 2.6.0

No source, crop, caption or step is dropped to fit a limit. A source can have many crops.
The crop array controls both the latent batch order and the caption order.

For example, given 32 authorized managed image IDs in source order and
32 matching captions, each image at least 512 × 512, use the following
arguments for comfy.register and workflows.build respectively.

```python
assert len(image_ids) == len(captions) == 32
registration = {
    "name": "32 portraits",
    "declaration": {"profile": "lora-sheet-v1"},
    "graph": {
        "checkpoint": "example.safetensors",
        "crops": [
            {"source": i, "x": 0, "y": 0, "side": 512, "caption": caption}
            for i, caption in enumerate(captions, 1)
        ],
        "resolution": 512,
        "steps": 480,
        "rank": 4,
        "seed": 42,
        "preview": "sample_id, portrait",
    },
}
parameters = {("sheet" if i == 1 else f"sheet{i}"): key for i, key in enumerate(image_ids, 1)}
# registered is the result of comfy.register with registration above.
build = {"template": registered["id"], "parameters": parameters}
```

Only the validated training graph can exceed the ordinary four-image and
128-node limits. It uses at most 235 nodes, including the two preview paths.
The 256 KiB definition budget includes installed node specifications.
The existing aggregate staging budget counts each binding, including repeated
IDs. Each source must be a single frame at most 4096 pixels per side.
Storage quotas, installed widget ranges and operator policy can be tighter.
The 300-second managed staging deadline covers input preparation and submission,
not GPU execution. Poll the original job until terminal.

## Training resolution

Controller 2.7.0 accepts integer `graph.resolution` values 256 (default),
512, 768 and 1024. Crop coordinates and side lengths refer to the source
image. Every crop is resized to the chosen square size before VAE encoding.
Both previews remain 512 × 512. Ordinary image generation has independent
dimensions. Upsampling a small crop cannot recover missing detail.

For a short comparison, reuse the example registration and managed inputs.
Create and check one definition at a time. Change only the training size
between runs. Each run starts from the same base checkpoint.

```python
size = 768
trial = {
    **registration,
    "name": f"Portrait check {size}",
    "graph": {**registration["graph"], "resolution": size, "steps": 4},
}
```

### Staged acceptance on a 16 GiB GPU

Start with a small set at 512, then 768, then 1024, four steps each.
Check every ImageScale, both preview dimensions, the verified weight digest
and `jobs.result.lora.resolution`. Record elapsed time, sampling interval,
peak observed VRAM and the return to idle privately. Confirm admission with
the next short job. Repeat with all intended inputs only with memory headroom.
Stop on OOM or uncertain status. Retain evidence and reconcile the original
job before any new submission. Never retry or downscale automatically.
Keep longer training, visual evaluation and shared registration separate.

Generation MCP 2.8.0 embeds Controller 2.7.0. Drain pending work before
upgrading the facade. Verify health, then refresh the Generation catalog
entry in Hub for the changed `comfy.register` description. The 29 tool
schemas, grants and Hub executable stay unchanged from MCP 2.7.0.

## Selecting multiple images from Files

Use the client-side helper in [lora_files.py](../src/flamoris_generation_mcp/lora_files.py).
This is a composition of existing tools. It does not add a server-side filesystem
mount, a Studio file picker or a new Hub endpoint. The authorized MCP client
relays bounded chunks in memory. Keep chunk payloads out of chat and logs.
Use only images within the per-input cap and allowed transfer policy.

Provide two async callbacks accepting (operation, arguments) which route through
the authenticated Files and Generation sessions and return structured dictionaries.
When using a Hub, map each operation to its configured upstream tool name.
Choose one Files upstream for the batch. Pass full Files stat results (including
revision, root_id, path, sha256 and size_bytes) in the same order as crop sources.

```python
from flamoris_generation_mcp.lora_files import prepare_lora_files

# Inside an async MCP client with two authorized callbacks and a registered template
sources = [await files("files.stat", item) for item in selected_images]
params = await prepare_lora_files(files, generation, sources)
workflow = await generation("workflows.build", {"template": registered["id"], "parameters": params})
```

Check workflow.images and the crop routing before submitting once. The helper
only stages managed inputs. A changed revision, wrong hash or failed upload stops
preparation. No training starts on that path. Existing managed inputs expire under
the normal retention policy. The LoRA weights themselves stay on the provider.

## Opt-in registration (2.5.0)

Training never publishes a model. Registration makes a weight visible to all users
of the shared catalog. Use a dedicated trusted model directory. Only the operator
and Controller may write it. Do not grant model directory write access to clients.

1. Configure signed Hub provenance and its matching Generation verifier. Set
   FLAMORIS_LORA_GRANTS to a JSON array. The default is empty. For example,
   `[{"issuer":"test","subject":"client-a","allow_register":true}]` grants
   listing and promotion for that verified identity. Omit allow_register for
   listing only. Internal HTTP and anonymous clients cannot perform either action.
2. Mount the original output hierarchy read-only at FLAMORIS_COMFYUI_OUTPUT_ROOT.
   Use a non-root service identity authorized to read training weights. For 0600
   weights use an operator-managed read-only UID-mapped mount mapping the owner
   to the service, or grant the service read ACL on each approved weight only.
   Grant directory read/traverse on the path. Keep unrelated outputs private.
   No recursive permission changes. Mount the first configured lora model root
   read/write, with atomic hard links, shared with the provider's LoRA search path.
   Use a setgid directory with a dedicated provider reader group for 0640 files.
   The service must read and traverse every configured lora root. Use absolute
   paths without symlinks. The storage must support fsync. Configure mounts and
   grants at rollout. Subsequent promotions require no restart.
3. Retrieve jobs.result once. For old completed jobs keep metadata, immutable
   definitions and source weights. For unsigned historical receipts only, an
   operator may attribute verified IDs via a grant's legacy_jobs array. If an
   old status poll dropped the receipt, supply recovered on the same grant,
   keyed by job ID with sha256, bytes and pairs from an independently retained
   receipt. This cannot replace an existing receipt or another signed owner.
4. Call loras.list, passing next_cursor as after until null, even on empty
   pages. Pages inspect 16 archive IDs. Compare the receipt to the expected
   digest. Call loras.register with job_id, sha256 and model_name (for example
   sample_v1.safetensors, 1–96 ASCII alphanumerics, underscores or hyphens
   before the extension, starting with an alphanumeric). No path inputs.
5. Check status registered or already_registered and ready. The latest regular name
   per job is recorded and rechecked on listing. Other aliases remain on disk.
   A lora_reflection_failed result means publication succeeded but the provider
   did not confirm its selector. Check mounts and LoraLoader before retrying
   the same registration. For lora_reconcile_required inspect models.list/get
   and reconcile the same digest and name. Never automatically resubmit a job.
   lora_forbidden and lora_not_available indicate denied or missing eligibility.
   lora_mount_required and lora_permission_denied require operator action.
   With lora_verification_failed inspect the receipt, layout and source.
   For lora_name_conflict choose a free name. Original weights are retained.
6. Confirm models.list(kind=lora) and models.get using the returned model_id.
   Build text-to-image-lora with the returned model_name in loras[].name.
   Compare with text-to-image using identical checkpoint, prompts, seed, size,
   sampler, scheduler, steps, CFG and denoise. Submit each once and verify the
   resulting images separately. Registration does not prove inference success.

## Direct Files import (2.7.0)

Use `inputs.import_files` on the external Generation MCP with the matching
29-tool Hub catalog. The existing upload tools and client helper remain available.
No Studio account or API token confers permission. Imported inputs use the existing
external managed-input namespace. As with uploads, restrict the service to trusted
clients allowed to share those images and keep input IDs private.

### Operator setup

Enable signed Hub provenance first (see [external provenance](EXTERNAL_PROVENANCE.md)).
Keep the following environment settings in deployment-owned configuration outside
the distribution. Verify that upgrades retain them. Without all three and a
matching verified actor the operation fails before any request to Files.

* `FLAMORIS_FILES_ORIGIN` is a fixed private HTTPS origin with an optional port.
  Allow connections only to the approved Files binary service. Use trusted TLS.
* `FLAMORIS_FILES_TOKEN` is a dedicated Files service credential (32–512 printable
  non-space ASCII characters). Keep it separate from Studio, Hub and Controller
  credentials. Do not put it in tool arguments or the Hub catalog.
* `FLAMORIS_FILES_GRANTS` is a JSON array. A synthetic example follows.
  Each grant permits one folder and descendants for one verified issuer and subject.
  Prefixes are relative and have no leading or trailing slash. Grant only folders
  whose images may enter the shared managed-input store.

```json
[{"issuer":"test","subject":"client-a","root_id":"assets","prefix":"training/example"}]
```

### Request and recovery

Record a new private random UUID (32 lowercase hex digits) as `batch_id` and
the ordered `sources` before calling. Send only the five fields below from each
Files stat. The following synthetic values illustrate the format.

```json
{
  "batch_id":"1234567890abcdef1234567890abcdef",
  "sources":[{
    "root_id":"assets","path":"training/example/face.png","size_bytes":32768,
    "revision":"sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "sha256":"sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  }]
}
```

Use 1–32 PNG, JPEG or WebP images, at most 8 MiB each and 128 MiB combined.
Generation validates the full manifest before network access. It requests a
revision-bound download lease, verifies a single bounded range and SHA-256,
then uses the shared Controller to validate and publish the image. Neither
image bytes nor transfer credentials are part of the tool response.

Only on `complete=true` pass `parameters` (sheet, sheet2, …) to workflows.build.
Reuse that same mapping with each registered resolution while the IDs remain
valid. For a subset, keep the source order, renumber the selected sources
consecutively from one and update every crop's source index before registration.
Keep the original coordinates, captions and image digests fixed.
On an interrupted transfer, `complete=false` reports the first one-based
`failed_source` and confirmed prefix. No training is submitted. After checking
the cause, explicitly repeat the same batch and manifest, including after a lost
reply. Finished inputs are reused under the same grant, origin and service key.
An unfinished image may be downloaded again. Controller offsets resume the
upload. A call has a 45-second processing budget. Use a fresh batch ID for
expired inputs or changed sources. No automatic fallback or source deletion.
