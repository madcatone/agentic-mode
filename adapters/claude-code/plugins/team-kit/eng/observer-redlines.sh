#!/bin/sh
# observer-redlines.sh — PreToolUse hook (matcher: Bash) for the observer role.
#
# Claude Code hook contract (mirrors reviewer-git-only.sh):
#   - stdin:  hook JSON (tool_name / tool_input.command). Parse failure -> deny.
#   - allow = print NOTHING and exit 0.
#   - deny  = exactly one line:
#       {"hookSpecificOutput":{"hookEventName":"PreToolUse",
#        "permissionDecision":"deny","permissionDecisionReason":"..."}}
#     assembled with jq, never hand-concatenated.
#
# Implements the observer SKILL.md §6 red lines a machine can decide:
#   - L150 forbidden commands: `herdr server stop` / `herdr workspace close`
#     in any form -> deny. Scanned across the whole command text with
#     ; && || | ` $( and newlines as segment separators, so a forbidden
#     pair cannot hide inside a compound command or a substitution.
#   - L146 explicit target: herdr agent/pane verbs that take a target must
#     pass one explicitly, immediately after the verb (the herdr contract's
#     documented syntax). Omitting it hits the UI-focused pane -- the
#     user's terminal. Verbs: agent get/read/wait/prompt/send-keys/rename,
#     pane close/run/send-text. Commands without a target by design
#     (agent list, agent start, pane split, api snapshot) allow.
#
# NOT hook-enforceable (stay in observer SKILL.md §6 prose): the HERDR_ENV=1
# environment gate, blocked-no-answering, own-objects-only, and the
# user-explicit-consent rule for stopping an agent (send-keys ctrl+c /
# pane close on one of your own panes passes this hook but stays behind the
# human gate).
set -u

input=$(cat)

deny() { # <reason>
  printf '%s\n' "$(jq -c -n --arg r "$1" \
    '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"deny",permissionDecisionReason:$r}}')"
  exit 0
}

# Parse failure -> deny outright (never let an unreadable payload through).
printf '%s' "$input" | jq -e . >/dev/null 2>&1 || deny "observer red line: cannot parse hook input"

cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // ""')

# Nothing to scan (no command field) -> silent allow.
[ -n "$cmd" ] || exit 0

# Segment-split so a compound command cannot smuggle a forbidden herdr pair
# past a first-segment-only scan. Splitting at every separator char (& ( ) ; | `)
# segments strictly finer than shell parsing would, so nothing can hide; tr is
# used instead of sed because BSD sed renders a replacement \n as a literal n.
work=$(printf '%s' "$cmd" | tr '&();|`' '\n\n\n\n\n\n')

scan_segment() {
  herdr_idx=0
  i=1
  for t in "$@"; do
    [ "$t" = "herdr" ] && herdr_idx=$i
    i=$((i + 1))
  done
  [ "$herdr_idx" -eq 0 ] && return 0
  shift $((herdr_idx - 1))
  shift                          # drop tokens before, then 'herdr' itself
  grp=''
  while [ "$#" -gt 0 ]; do
    case $1 in -*) shift ;; *) grp=$1; shift; break ;; esac
  done
  case $grp in
    server|workspace)
      for t in "$@"; do
        case $t in
          stop|close)
            deny "observer red line: 'herdr server stop' / 'herdr workspace close' are forbidden (observer SKILL.md §6)"
            ;;
        esac
      done
      ;;
    agent|pane)
      verb=''
      while [ "$#" -gt 0 ]; do
        case $1 in -*) shift ;; *) verb=$1; shift; break ;; esac
      done
      case $verb in
        get|read|wait|prompt|send-keys|rename|close|run|send-text)
          tgt=''
          if [ "$#" -gt 0 ]; then
            case $1 in -*) : ;; *) tgt=$1 ;; esac
          fi
          if [ -z "$tgt" ]; then
            deny "observer red line: 'herdr $grp $verb' needs an explicit target (omitting it hits the UI-focused pane -- the user's terminal)"
          fi
          ;;
      esac
      ;;
  esac
  return 0
}

# The here-doc (not a pipe) keeps the loop in the current shell, so a deny
# exits the whole hook immediately.
while IFS= read -r seg; do
  [ -n "$seg" ] || continue
  # Unquoted "$seg" expansion is deliberate word splitting for tokenization.
  scan_segment $seg
done <<HERDEOF
$work
HERDEOF

# No red line hit -> silent allow: no output, exit 0.
exit 0
