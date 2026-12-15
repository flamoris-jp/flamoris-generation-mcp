# Paid image workflow

The shared Controller supports the optional [Nano Banana recipe](https://github.com/flamoris-jp/flamoris-generation-controller/blob/64a583f2fba591165a4155e8b0b708c2c15c0328/docs/NANO_BANANA.md).
No new MCP tools or Hub catalog changes. The hosting service reads
FLAMORIS_NANO_KEY_FILE and FLAMORIS_NANO_MONTHLY_CALLS through CoreSettings.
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
