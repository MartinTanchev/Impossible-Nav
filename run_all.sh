#!/usr/bin/env bash
# Reproduce every result in the project. Each resumable runner is called until it
# prints "complete"; finished work is cached in the .jsonl files, so a rerun on the
# shipped results only re-renders tables and figures.
#
#   ./run_all.sh            everything
#   ./run_all.sh --no-dtn   skip the space (DTN) application
#
# CCSDS data: pass nothing to use $CCSDS_DATA or ../esa/ccsds-dtn-reference-scenarios
#   git clone --depth 1 https://github.com/esa/ccsds-dtn-reference-scenarios ../esa/ccsds-dtn-reference-scenarios
# The pre-registration is NOT re-frozen here (study/prereg/freeze.py ran once, before
# the fresh floors existed); scoring it again is idempotent.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}

until_complete() {  # rerun a resumable script until it reports completion
  for i in $(seq 1 200); do
    out=$("$PY" "$@")
    echo "  $out"
    [[ "$out" == *complete* ]] && return 0
  done
  echo "gave up after 200 rounds: $*" >&2; return 1
}

echo "== tests";                     "$PY" -m pytest -q tests
echo "== early demo";                "$PY" run_demo.py && "$PY" analysis.py
echo "== part 1 (Theorem 1, Lemma 2)"
until_complete part1/run_sweep.py
"$PY" part1/diameter_control.py && "$PY" part1/lemma_checks.py && "$PY" part1/analyze.py
echo "== degradation model";         until_complete study/run_degradation.py; "$PY" study/fit_degradation.py
echo "== pre-registered transfer";   "$PY" study/prereg/evaluate.py
echo "== online agents";             until_complete study/run_online.py; "$PY" study/analyze_online.py
echo "== thrashing";                 until_complete study/thrash/run.py; "$PY" study/thrash/analyze.py
echo "== one-way graph study";      until_complete study/oneway/run.py; until_complete study/oneway/derive.py; "$PY" study/oneway/analyze.py
echo "== baselines";                 until_complete study/baselines/run.py; "$PY" study/baselines/analyze.py
[[ "${1:-}" == "--no-dtn" ]] && exit 0
echo "== DTN synthetic";             until_complete study/dtn/run.py; "$PY" study/dtn/analyze.py
"$PY" study/dtn/run_constellation.py
echo "== CCSDS";                     "$PY" -I study/ccsds/run.py
echo "== done."
