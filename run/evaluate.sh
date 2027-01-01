#!/usr/bin/env bash
# Run in a disposable, isolated environment. Generated programs are untrusted.
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:?Expected single_turn or multi_turn}"
dataset="${DATASET:-comp}"
backend="${BACKEND:-local}"
py="${PYTHON:-python3}"
case "$mode" in single_turn|multi_turn) ;; *) echo "Invalid mode" >&2; exit 2 ;; esac
case "$dataset" in
  comp) harness=harness.py; version=full-v1 ;;
  repo) harness=harness_repo.py; version=reviewed-v1 ;;
  *) echo "DATASET must be comp or repo" >&2; exit 2 ;;
esac
case "$backend" in
  local)
    model="${MODEL_NAME:-Llama-3.1-8B-Instruct}"
    args=(--model_path "${MODEL_PATH:-models/$model}" --tensor_parallel_size "${TENSOR_PARALLEL_SIZE:-4}")
    ;;
  api)
    model="${MODEL_NAME:?Set MODEL_NAME}"
    : "${API_KEY:?Set API_KEY}" "${API_URL:?Set API_URL}"
    args=(--model_name "$model")
    ;;
  *) echo "BACKEND must be local or api" >&2; exit 2 ;;
esac
split="${SPLIT_DIR:-data/$version}"
base="${RUN_DIR:-result/$version/$dataset/$backend/${model//\//_}/$mode}"
manifest="$split/$dataset.manifest.json"
mkdir -p "$base"
"$py" -B run/prepare.py --dataset "$dataset" --output_dir "$split"
"$py" -B "run/$mode/inference_$backend.py" --dataset "$dataset" \
  --input_file "$split/$dataset.json" --output_dir "$base/predictions" "${args[@]}"
unset API_KEY API_URL OPENAI_API_KEY
"$py" -B run/merge_results.py "$manifest" "$base/predictions" "$base/inference.json"
"$py" -B "run/$mode/$harness" --model_name "$model" \
  --input_path "$base/inference.json" --output_dir "$base/judged" --main_code "$base/tmp/main.py"
"$py" -B run/merge_results.py "$manifest" "$base/judged" "$base/harness.json"
stat_args=()
if [[ "$mode" == multi_turn ]]; then stat_args=(--dataset "$dataset"); fi
"$py" -B "run/$mode/stat.py" --input "$base/harness.json" --output "$base/scores.json" \
  ${stat_args[@]+"${stat_args[@]}"}
