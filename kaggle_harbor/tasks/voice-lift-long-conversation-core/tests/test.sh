#!/bin/bash
# Verifier entrypoint for voice-lift-long-conversation-core (text-only, v0).
# Runs the mechanical conformance checks in /tests/test_outputs.py and writes a
# binary reward to /logs/verifier/reward.txt (1 = all checks pass).
# pytest and the CTRF plugin are baked into tests/Dockerfile; no network needed.
set -uo pipefail

mkdir -p /logs/verifier

if pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
