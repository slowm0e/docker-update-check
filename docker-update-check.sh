#!/usr/bin/env bash
# docker-update-check.sh - web edition: the core check, made machine-readable.
# Prints one tab-separated line per container:
#   name  image  created  age_days  status  version
# status is one of: uptodate | update | local | unreachable
# Read-only: never pulls, stops, removes or recreates anything.

set -uo pipefail

image_version() {
  local v
  v=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.version"}}' "$1" 2>/dev/null)
  if [[ -z "$v" || "$v" == "<no value>" ]]; then
    v="built $(docker image inspect -f '{{.Created}}' "$1" 2>/dev/null | cut -c1-10)"
  fi
  echo "$v"
}

remote_digest() {
  docker buildx imagetools inspect "$1" 2>/dev/null | awk '/^Digest:/ {print $2; exit}'
}

declare -A remote_cache

while read -r c; do
  [[ -z "$c" ]] && continue
  image=$(docker inspect -f '{{.Config.Image}}' "$c")
  running_id=$(docker inspect -f '{{.Image}}' "$c")
  created=$(docker inspect -f '{{.Created}}' "$c")
  days=$(( ( $(date +%s) - $(date -d "$created" +%s) ) / 86400 ))
  version=$(image_version "$running_id")

  local_digests=$(docker image inspect -f '{{range .RepoDigests}}{{.}} {{end}}' "$running_id" 2>/dev/null)
  if [[ -z "$local_digests" ]]; then
    status=local
  else
    if [[ -z "${remote_cache[$image]+x}" ]]; then
      remote_cache[$image]=$(remote_digest "$image")
    fi
    remote=${remote_cache[$image]}
    if [[ -z "$remote" ]]; then
      status=unreachable
    elif [[ "$local_digests" == *"@$remote"* ]]; then
      status=uptodate
    else
      status=update
    fi
  fi

  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$c" "$image" "${created:0:10}" "$days" "$status" "$version"
done < <(docker ps -a --format '{{.Names}}' | sort)
