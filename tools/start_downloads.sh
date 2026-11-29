#!/usr/bin/env bash
# Start every dataset download as its own detached process, so the datasets download in
# parallel and keep running after the SSH session ends. Safe to re-run: a job that is
# still alive or already finished is skipped, the others resume where they stopped.
#
#   bash tools/start_downloads.sh
#
# Concurrency is per job and matters: hf-mirror.com rate-limits this host above roughly
# 24 concurrent connections, so the two hf jobs use 12 each. ModelScope showed no such limit.
set -u
REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
DATA_ROOT=${DATA_ROOT:-/opt/dpcvol/models/hello-llm-data}
SEED=${SEED:-20261129}
export HF_ENDPOINT=${HF_ENDPOINT:-https://hf-mirror.com}
mkdir -p "$DATA_ROOT/raw" "$DATA_ROOT/logs" "$DATA_ROOT/run"

job() {  # job <name> <workers> <source> <repo> [extra download_dataset.py args...]
  local name=$1 workers=$2 source=$3 repo=$4; shift 4
  local sup_pid="$DATA_ROOT/run/$name.pid" summary="$DATA_ROOT/raw/$name/_download_summary.json"
  if [ -f "$sup_pid" ] && kill -0 "$(cat "$sup_pid")" 2>/dev/null; then
    echo "skip $name: already running"; return
  fi
  if [ -f "$summary" ] && grep -q '"state": "finished_ok"' "$summary"; then
    echo "skip $name: finished"; return
  fi
  # The supervisor restarts a run that exits with an error (manifest API unreachable at
  # start, a file that ran out of attempts, ...); the download then resumes from .part files.
  setsid nohup bash -c '
      n=0
      until python3 "$0" --name "$1" --workers "$2" --source "$3" --repo "$4" --dest "$5" "${@:6}"; do
        rc=$?; n=$((n + 1))
        [ "$n" -ge 30 ] && { echo "supervisor: giving up after $n runs (last exit code $rc)"; exit 1; }
        echo "supervisor: run $n exited with $rc, restarting in 60s"; sleep 60
      done' \
      "$REPO_DIR/tools/download_dataset.py" "$name" "$workers" "$source" "$repo" "$DATA_ROOT/raw/$name" "$@" \
      >> "$DATA_ROOT/logs/$name.log" 2>&1 < /dev/null &
  echo $! > "$sup_pid"
  echo "started $name  source=$source workers=$workers"
  sleep 3   # stagger the start: every job first queries the mirror's API for its file manifest
}

job fineweb                       12 hf HuggingFaceFW/fineweb          --include sample/350BT/
job codeparrot-github-code-clean  12 hf codeparrot/github-code-clean   --include data/
job fineweb-2                     16 ms HuggingFaceFW/fineweb-2        --include data/cmn_Hani/train/
job finemath                       8 ms HuggingFaceTB/finemath         --include finemath-3plus/
job finepdfs-zh                    4 ms HuggingFaceFW/finepdfs         --include data/cmn_Hani/train/
job finepdfs-en                    4 ms HuggingFaceFW/finepdfs         --include data/eng_Latn/train/ --sample 8 --seed "$SEED"

# Dashboard: rewrites ${DASHBOARD_HTML} every 10 s (the notebook's JupyterLab serves the
# work directory at /files/dashboard.html) and serves the same page on 127.0.0.1:8181 for
#   ssh -N -L 8181:127.0.0.1:8181 -p 31418 naie@10.65.183.50   ->   http://127.0.0.1:8181/
DASHBOARD_HTML=${DASHBOARD_HTML:-/home/naie/work/dashboard.html}
dash_pid="$DATA_ROOT/run/dashboard.pid"
if [ -f "$dash_pid" ] && kill -0 "$(cat "$dash_pid")" 2>/dev/null; then
  echo "skip dashboard: already running"
else
  setsid nohup python3 "$REPO_DIR/tools/dashboard.py" --data-root "$DATA_ROOT" --interval 10 \
      --static-out "$DASHBOARD_HTML" --listen 127.0.0.1:8181 \
      >> "$DATA_ROOT/logs/dashboard.log" 2>&1 < /dev/null &
  echo $! > "$dash_pid"
  echo "started dashboard (pid $!) -> $DASHBOARD_HTML and http://127.0.0.1:8181/"
fi
