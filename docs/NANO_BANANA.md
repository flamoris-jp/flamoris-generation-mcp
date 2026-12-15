# Paid image workflow

The shared Controller supports the optional [Nano Banana recipe](https://github.com/flamoris-jp/flamoris-generation-controller/blob/cdd4d725aacdf9807654cf8a5ae79e3e6e2483df/docs/NANO_BANANA.md).
No new MCP tools or Hub catalog changes. The hosting service reads
FLAMORIS_NANO_API_KEY or FLAMORIS_NANO_KEY_FILE and the separate image and video limits through CoreSettings.
Only enable for trusted callers approved to spend and transmit content to Google.
Discover nano-banana-3 in workflows.list descriptors. Confirm user intent and cost
before setting accept_google_charge. Submit once. Never retry an uncertain job.

## Video

Set FLAMORIS_OMNI_MONTHLY_CALLS explicitly to enable paid video using the same
key. This is an independent call count, disabled by default. Use the
gemini-omni-1.2-flash template documented in the linked Controller guide.
Read the video_clip role from the completed job. There is no automatic paid
image-to-video chain. Reuse a generated image via inputs.create and explicitly
select it as a reference for the new video request.

## Enable on an existing installation

Use a private terminal on the service host. Choose monthly attempt limits for images
and videos separately, including unsuccessful or unconfirmed calls. Zero disables that
route. All clients authorized for generation share the key and limits. These controls
do not enforce a currency budget. Review the service account billing settings.

Run the following before a managed container update, substituting the installed
configuration path and the approved limits. The helper accepts the key only through
a hidden terminal prompt. It checks both configured models without generating media.

```sh
sudo python3 -I scripts/configure-gemini.py --env-file /absolute/path/config/runtime.env \
  --image-calls "$IMAGE_LIMIT" --video-calls "$VIDEO_LIMIT" --check-models
```

The existing runtime.env must be a root-owned regular file with mode 0600.
The inline key is stored as cleartext in this private file. Docker administrators
can inspect the service environment. Do not print it or upload diagnostic dumps.
To rotate an existing inline key, add --replace-key. For deployments using a
read-only secret file, keep FLAMORIS_NANO_KEY_FILE and omit --check-models.
The helper updates configuration only. Apply the compatible release using
Updater to recreate the container with the new environment. Restarting the
existing container does not reload an environment file. Verify availability
via generation health and the Image and Video workspaces before considering a
paid test. Generated clips are temporarily stored in Google Files for retrieval.
