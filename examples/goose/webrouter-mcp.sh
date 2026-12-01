#!/bin/sh
set -eu

webrouter_mcp=$(command -v web-router-mcp) || {
    printf '%s\n' 'Install WebRouter with the MCP extra and activate its environment.' >&2
    exit 127
}
case "$webrouter_mcp" in
    /*) ;;
    *) webrouter_mcp="$PWD/$webrouter_mcp" ;;
esac

# WebRouter can discover credentials through the environment, home and working directory.
isolated_home=$(mktemp -d)
case "$isolated_home" in
    /*) ;;
    *) isolated_home="$PWD/$isolated_home" ;;
esac
trap 'rm -rf -- "$isolated_home"' 0

terminate() {
    trap '' HUP INT TERM
    if [ -n "${!-}" ]; then
        kill "$!" 2>/dev/null || :
        wait "$!" 2>/dev/null || :
    fi
    exit "$1"
}

trap 'terminate 129' HUP
trap 'terminate 130' INT
trap 'terminate 143' TERM
cd "$isolated_home"
# Preserve MCP stdin while the shell waits for the child and handles signals.
exec 3<&0
env -i PATH=/usr/bin:/bin HOME="$isolated_home" \
    WEB_ROUTER_MCP_TOOLS=search,extract WEB_ROUTER_MCP_LOAD_ENV=off \
    WEB_ROUTER_MCP_REMEMBERED_ENV=off WEB_ROUTER_MCP_CWD_ENV=off \
    "$webrouter_mcp" <&3 3<&- &
exec 3<&-
wait "$!"
