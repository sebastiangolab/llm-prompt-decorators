#!/usr/bin/env bash
# Run the tests in CI and report the result as annotations: unlike job logs,
# annotations can be read without signing in to GitHub.
set -o pipefail
status=0
uv run pytest -q -rfEs --tb=short 2>&1 | tee pytest.log || status=$?
echo "::notice title=pytest::$(tail -n 1 pytest.log)"
if [ "$status" -ne 0 ]; then
  # An annotation is one line: escape %, CR and LF.
  body=$(tail -c 60000 pytest.log | sed 's/%/%25/g; s/\r/%0D/g' | awk '{printf "%s%%0A", $0}')
  echo "::error title=pytest failures::$body"
fi
exit $status
