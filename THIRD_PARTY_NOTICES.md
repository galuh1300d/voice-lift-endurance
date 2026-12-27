# Third-party notices and provider terms

This repository's own code and documentation are licensed under the dual
license in `LICENSE`. The items below are not re-licensed by this project.

## Deepgram outputs (`runs/`)

`runs/deepgram-live-20261220T044457/` and the `runs/agent-*` and
`runs/session-*` folders were produced by calls to the Deepgram API using the
official `deepgram-sdk` (Nova-3 STT, managed `gpt-4o-mini` LLM, Aura-2 TTS).
The captured transcripts, provider metadata, request IDs, and audio files
were generated with the account owner's explicit consent.

- They remain subject to Deepgram's terms of service and privacy policy.
- No API key, credential, account identifier, or billing snapshot is stored
  in the repository. See `docs/deepgram.md` for the credential-handling
  procedure.
- Deepgram models (Nova-3, Aura-2) and OpenAI (`gpt-4o-mini`, provided as a
  Deepgram-managed LLM) are the property of their respective owners.
- Redistribution of provider output audio may be restricted by those terms.
  Before publishing a public dataset, prefer including the JSON reports and
  removing raw provider audio unless you have confirmed redistribution rights.

## Synthetic speech fixtures (`assets/`)

The learner clips under `assets/student/` and voice profiles under
`assets/voices/` were rendered with `edge-tts` 7.4.2 (Microsoft Edge online
speech synthesis voices such as `en-US-AvaNeural`). They are synthetic
fixtures, not recordings of real people and not a deepfake of any real
person. Use is subject to Microsoft's applicable terms for that service.

- `assets/student/manifest.json` and `assets/voices/manifest.json` record
  renderer, version, voice ID, and SHA-256 hashes.
- Regenerating the fixtures requires network access to `edge-tts` and is not
  part of the offline test suite.

## Python dependencies (optional)

The benchmark runtime uses only the Python standard library. Optional live
integration tools pin:

- `deepgram-sdk==7.24.0` (MIT)
- `edge-tts==7.4.2` (GPL-3.0)

`tools/.venv-tts/` and `tools/mcp/node_modules/` are local environments and
are excluded from the public bundle; their own licenses are not copied.

## Development-only browser helpers

`tools/mcp/` and `tools/browser_mcp_*.mjs` are personal local automation
helpers and are excluded from the public bundle.
