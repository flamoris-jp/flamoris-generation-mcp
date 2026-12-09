# AnimeGen / Wan video candidate

## MiniMax H3 (1.3.0)

The matched Controller 1.3.0 adds declaration version 3 for the optional silent
`minimax-h3-video-v1` profile. See the owning
[H3 contract](https://github.com/flamoris-jp/flamoris-generation-controller/blob/main/docs/MINIMAX_H3.md)
and [Controller #34](https://github.com/flamoris-jp/flamoris-generation-controller/issues/34).
H3 uses 17k+5 frames, dimensions in multiples of 32 and fixed 24 FPS. Wan
declaration version 2, identities and behavior remain unchanged.

There are no new MCP operations. Model installation, operator-approved node
policy, installed contracts and real GPU qualification are operational steps;
the facade does not perform them. Synthetic H3 tests cover shared MCP/HTTP input
ownership, one submission, duplicate admission rejection and verified silent MP4
transfer using both native and legacy output metadata schemas.

Controller [#31](https://github.com/flamoris-jp/flamoris-generation-controller/issues/31)
owns the resumed video implementation from [#25](https://github.com/flamoris-jp/flamoris-generation-mcp/issues/25).
Generation MCP 1.2.1 pins the corresponding Controller source candidate and
keeps the same 25 tools and authenticated internal HTTP authority. There is
no new service, alternate execution engine or MCP-specific video job store.

## External contract

Use the existing `comfy.register/get`, `inputs.*`, `workflows.build/save`,
`jobs.submit/status/result/cancel` and `assets.list/prepare/read` operations.
`declaration` remains an ordinary JSON object, so this feature needs no new
tool or wire argument in the Hub's current generic static catalog.

The Controller [video contract](https://github.com/flamoris-jp/flamoris-generation-controller/blob/14674286e14214dc1f51ded1721ee4820175d443/docs/VIDEO.md)
defines declaration v2, metadata v4, schema-11 saved recipes, `video.generate`,
the bounded `wan-video-v1` profile and exact output validation. That fixed
commit is published in Controller PR #33. The compatibility contract is source-defined; deployment-specific
registration and output evidence are recorded privately.

I2V requires a managed `start_image`. FLF2V requires a second, distinct graph
binding for managed `end_image` and the actual `WanFirstLastFrameToVideo` node.
An end image is never silently discarded. Mode belongs to the immutable
definition; unexpected or missing role parameters reject before submission.
Image declaration v1 and existing images/native recipes remain compatible.

The facade passes declarations to Controller's installed-node/operator-policy
validation. It does not invent an AnimeGen graph, download models or switch
the GPU. Review the actual graph candidate and installed contracts before production
registration; a successful GPU run is a separate acceptance step. Synthetic fixtures in tests are
not production graphs or evidence of model compatibility.

`jobs.status` reports provider state. Successful result/asset delivery additionally
requires a decoded MP4/H.264 matching the submitted dimensions, FPS, frame count
and timestamps. Use `assets.prepare/read` for bounded transfer and verify SHA-256.
A GIF, WebM, image preview, corrupt movie or another job's filename is rejected.
Existing unknown reservations, restart/no-replay, targeted cancellation, input
leases and output retention protections remain in effect.

## CI validation and deployment preconditions

The matching tests exercise MCP registration/upload/submission and authenticated
internal HTTP build/content transfer against one shared Controller, for both
modes. They use synthetic conditioning nodes, native/legacy metadata fixtures
and tiny locally encoded MP4s without GPUs or model services.

Version 1.2.1 supports only the native SaveVideo V3 MP4/H.264 branch with constant
flat API inputs format=mp4 and format.codec=h264. General dynamic inputs,
optional encoding branches and nested JSON remain rejected. Legacy static
graphs retain their original identity and representation.

Before using a deployment, its operator separately reviews actual API-format
graphs, installed metadata, model roots, node policy, managed inputs and resource
limits. Do not weaken confinement or substitute a direct provider request for a
policy rejection. Host names, launch settings, private bindings, production
material names, actual JOBs and visual/VRAM results belong in private records.

There is no Studio Video editor in this contract. Existing linked-result
discovery and verified MP4 delivery remain the result path. For a generic
81-frame / 16-FPS recipe, encoded duration is 5.0625 seconds; do not silently
trim a final pose to describe it as exactly five seconds. Fake-provider CI is
not a model-compatibility or visual-quality receipt.
