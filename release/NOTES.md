# Generation MCP 2.11.1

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
