#!/usr/bin/env bash
# watch-actors.sh: live view of Agent Substrate Actor states
# usage: ./watch-actors.sh [atespace] [interval_seconds]
#        ADDR=host:port ./watch-actors.sh   (default localhost:8083)

ATESPACE="${1:-kagent}"
INTERVAL="${2:-1}"
ADDR="${ADDR:-localhost:8083}"

paint() {
  case "$1" in
    ACTOR_STATE_RUNNING)    printf '\033[1;32m%-10s\033[0m' RUNNING ;;
    ACTOR_STATE_SUSPENDED)  printf '\033[1;34m%-10s\033[0m' SUSPENDED ;;
    ACTOR_STATE_RESUMING)   printf '\033[1;33m%-10s\033[0m' RESUMING ;;
    ACTOR_STATE_SUSPENDING) printf '\033[1;33m%-10s\033[0m' SUSPENDING ;;
    ACTOR_STATE_CRASHED)    printf '\033[1;31m%-10s\033[0m' CRASHED ;;
    ACTOR_STATE_DELETING)   printf '\033[2m%-10s\033[0m' DELETING ;;
    *)                      printf '%-10s' "${1#ACTOR_STATE_}" ;;
  esac
}

printf '\033[1m%-8s  %-10s  %s\033[0m\n' TIME STATE ACTOR
prev="__init__"

while true; do
  if out=$(grpcurl -plaintext -d "{\"atespace\":\"$ATESPACE\"}" "$ADDR" \
        kagent.api.v1.SystemService/ListSubstrateActors 2>&1); then
    rows=$(jq -r '.actors[]? | [.metadata.name, .status.state] | @tsv' <<<"$out")
  else
    rows="ERROR"$'\t'"${out##*$'\n'}"
  fi

  if [[ "$rows" != "$prev" ]]; then
    ts=$(date +%T)
    if [[ -z "$rows" ]]; then
      printf '%s  \033[2m(no actors)\033[0m\n' "$ts"
    else
      while IFS=$'\t' read -r name state; do
        if [[ "$name" == ERROR ]]; then
          printf '%s  \033[1;31m%s\033[0m\n' "$ts" "grpcurl failed: $state"
        else
          printf '%s  %s  %s\n' "$ts" "$(paint "$state")" "${name#session-}"
        fi
      done <<<"$rows"
    fi
    prev="$rows"
  fi
  sleep "$INTERVAL"
done
