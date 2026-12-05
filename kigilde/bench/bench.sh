#!/usr/bin/env bash
# Durchsatz und Prefill messen, so wie für den Vergleich Qwen4 / Flash-Next (04.12.2026).
#
#   kigilde/bench/bench.sh http://127.0.0.1:8000 qwen4-35b-a3b qwen4
#
# Braucht llama-benchy (pip install llama-benchy, getestet mit 0.4.0). Als Tokenizer dient
# Qwen/Qwen3.8-Flash-Next für beide Modelle: die Qwen4-Originale sind gesperrt, das Vokabular
# (248.320) ist identisch.
#
# Achtung: llama-benchys pp-Spalte (Prefill-Tempo) ist bei Infernix unbrauchbar, weil der erste
# Stream-Chunk vor dem Ende des Prefills kommt. Prefill-Tempo aus dem Engine-Log lesen:
#   docker logs infernix-qwen4 2>&1 | grep "done |" | grep -o "prefill [0-9.k]* tok/s"
set -u
BASE=${1:?Basis-URL}; MODEL=${2:?Modellname wie --model-id}; TAG=${3:?Kurzname für die Dateien}
OUT=${OUT:-./messung}; mkdir -p "$OUT"
TOK=${TOKENIZER:-Qwen/Qwen3.8-Flash-Next}
B=${BENCHY:-llama-benchy}

# Decode: pp2048 / tg128, 1, 2 und 4 gleichzeitige Anfragen, je 3 Läufe, ohne Prefix-Cache
$B --base-url "$BASE/v1" --model "$TOK" --served-model-name "$MODEL" --tokenizer "$TOK" \
  --pp 2048 --tg 128 --concurrency 1 2 4 --runs 3 --no-cache --latency-mode generation \
  --format md --save-result "$OUT/$TAG-decode.md"

# Prefill: 8K und 32K Kontext, eine Anfrage
$B --base-url "$BASE/v1" --model "$TOK" --served-model-name "$MODEL" --tokenizer "$TOK" \
  --pp 8192 32768 --tg 32 --concurrency 1 --runs 2 --no-cache --latency-mode generation \
  --format md --save-result "$OUT/$TAG-prefill.md"
