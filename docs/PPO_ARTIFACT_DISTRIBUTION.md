# PPO artifact distribution

This mechanism distributes the existing PPO artifact without committing model
weights or runtime metadata to Git. The release manifest is separate from the
runtime manifest consumed by `PPOAgent`; the latter is shipped byte-for-byte
unchanged.

## Release package

On a trusted workstation with a validated local model/runtime-manifest pair:

```bash
TAG=ppo-v1.0.0
OUT=$(mktemp -d /tmp/stmaa-ppo-release.XXXXXX)
python scripts/ppo_artifact_distribution.py package \
  --model "models/ppo_trading_model.<sha256>.zip" \
  --metadata models/ppo_trading_model.zip.metadata.json \
  --tag "$TAG" --output "$OUT"
```

Replace `<sha256>` with the digest in the actual content-addressed model
filename. The packager verifies the model bytes against both runtime-manifest
fields (`model_sha256` and `artifact_file`), then writes three release assets:

- `ppo-distribution-manifest.json`: schema-versioned distribution metadata;
- `ppo_trading_model.<sha256>.zip`: immutable model generation;
- `ppo_trading_model.zip.metadata.json`: unchanged runtime manifest.

Review the generated manifest and record the package hashes before publishing.
Create a versioned GitHub Release and attach all three assets, for example:

```bash
gh release create "$TAG" \
  "$OUT/ppo-distribution-manifest.json" \
  "$OUT"/ppo_trading_model.*.zip \
  "$OUT/ppo_trading_model.zip.metadata.json" \
  --title "STMAA PPO $TAG" --notes "Versioned PPO model artifact release"
```

Do not reuse or silently replace a published tag. The GitHub Release is the
trusted distribution origin; the checksums detect damaged, mismatched, or
incomplete assets, but are not a digital signature against compromise of the
GitHub release account.

## Install

On the target checkout, use the exact manifest asset URL from the published
release:

```bash
python scripts/ppo_artifact_distribution.py install \
  --manifest-url "https://github.com/iFabbro/STMAA/releases/download/<tag>/ppo-distribution-manifest.json" \
  --models-dir models
```

The installer downloads to memory/staging before changing the active pointer.
It enforces HTTPS GitHub release URLs, validates the manifest structure and
release tag, checks asset sizes and SHA-256 values, and verifies that the
runtime manifest points to the exact content-addressed model generation.
Downloads are size-limited. No model deserialization or broker access occurs.

The installer publishes the immutable generation first, then atomically
replaces `models/ppo_trading_model.zip.metadata.json`. It uses the same
host-local lock filename and advisory-lock mechanism as `PPOAgent`. If active
manifest publication or directory durability confirmation fails, it attempts
to restore the previous manifest atomically. An unreferenced generation may
remain after a failed pointer switch; it is harmless and is intentionally not
pruned. Existing generations are never overwritten, and a corrupt existing
generation blocks installation.

Do not install while a STMAA process is running. The lock coordinates
cooperating local processes but is not a distributed lock. Keep the prior
content-addressed generations for recovery; do not run artifact pruning as
part of installation.

## Trust and compatibility

The distribution manifest schema is
[`schemas/ppo-distribution-manifest.schema.json`](schemas/ppo-distribution-manifest.schema.json).
The runtime manifest continues to be checked by the existing
[`ppo-artifact-manifest.schema.json`](schemas/ppo-artifact-manifest.schema.json)
and by `PPOAgent` at load time, including its independent SHA-256 verification.
This installer does not change `PPOAgent`, the model, runtime configuration,
Paper workflows, or trading behavior.
