# Generation MCP 2.12.2

- Fix Files Dropbox exchange start receipts: the exact start POST accepts a null error field on a successful receipt instead of rejecting it as an error. All remaining receipt, job, integrity, authorization and endpoint validation stays in place.
- Retain Controller 2.10.1, the existing 30-tool contract and Files 0.5.6 compatibility. No configuration migration is required for 2.12.1 installations.

## Retained 2.12.1

Fixes multi-chunk Files Dropbox export validation: `assets.read` reports the
whole prepared asset size, while the actual chunk length is separately checked.
Retains the same Controller 2.10.1 pin, 30 external tools, Files 0.5.6 reviewed
contract, signed ownership, explicit export grants, digest checks and retry
semantics. Updating preserves existing configuration and retained assets.

## Retained 2.12.0

Adds opt-in `assets.exchange_dropbox` for a pinned, caller-owned Generation asset
via existing Files 0.5.6 private raw HTTP upload and Dropbox exchange. The Controller
2.10.1 pin and existing 29 tools remain unchanged; refresh the matched 30-tool Hub
catalog. Disabled by default; no deployment, credentials, Dropbox receipt or media
retrieval acceptance is implied. See docs/FILES_EXCHANGE.md.

## Retained 2.11.1

Embeds Controller 2.10.1 for the additional native YuE2 ComfyUI source revision.
Retains exact existing manifests, checkpoints, profiles and external operations.
Changing the approved source revision requires explicit local requalification.

Retains 2.11.0 features:

Includes optional Studio training over private HTTP.
External tools remain unchanged. Requires separate mount and grant configuration.
Studio composer training requires the SheetSage2 provider, planner grant,
native YuE2 configuration and updated custom nodes. Acoustic training remains
optional. See Controller docs/STUDIO_TRAINING.md for rollout and limits.
Includes optional singing LoRA and owner-only WAV auditions. No public tools added.
