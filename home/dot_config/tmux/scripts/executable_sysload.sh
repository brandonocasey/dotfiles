#!/bin/sh
# tmux status: CPU busy percent over one second (all cores, 0-100), percent of memory in use,
# free disk space in GB, on macOS and Linux, and on Linux "io": the percent of that second
# the busiest disk had I/O in flight.
# Usage: sysload.sh [<pane tty> <pane command>]
# When the pane runs ssh, it shows "<host> <same stats>" for that host instead. The
# remote stats come from running this script there over ssh (BatchMode, 3s timeout),
# cached for 10s under $XDG_CACHE_HOME/tmux-sysload and refreshed in the background,
# so the status line never waits on the network; "unreachable" when ssh fails.
if [ "${2:-}" = ssh ]; then
  line=$(ps -t "${1#/dev/}" -o args= 2>/dev/null | awk '$1 ~ /(^|\/)ssh$/ { print; exit }')
  # shellcheck disable=SC2086
  set -- $line
  shift
  host=
  skip=
  for a in "$@"; do
    if [ -n "$skip" ]; then
      skip=
      continue
    fi
    case $a in
    -[bcDEeFIiJLlmOopQRSWw]) skip=1 ;;
    -*) ;;
    *)
      host=$a
      break
      ;;
    esac
  done
  if [ -n "$host" ]; then
    dir=${XDG_CACHE_HOME:-$HOME/.cache}/tmux-sysload
    mkdir -p "$dir"
    file=$dir/$(printf '%s' "$host" | tr -c 'A-Za-z0-9._@-' _)
    now=$(date +%s)
    stamp=$(head -n 1 "$file" 2>/dev/null)
    lock=$(cat "$file.lock" 2>/dev/null)
    if [ $((now - ${stamp:-0})) -ge 10 ] && [ $((now - ${lock:-0})) -ge 30 ]; then
      printf '%s\n' "$now" >"$file.lock"
      self=$0
      (
        text=$(ssh -o BatchMode=yes -o ConnectTimeout=3 "$host" 'sh -s' <"$self" 2>/dev/null) || text=unreachable
        [ -n "$text" ] || text=unreachable
        printf '%s\n%s\n' "$(date +%s)" "$text" >"$file.tmp" && mv "$file.tmp" "$file"
        find "$file.lock" -delete 2>/dev/null
      ) >/dev/null 2>&1 &
    fi
    text=$(tail -n +2 "$file" 2>/dev/null)
    printf '%s %s' "$host" "${text:-…}"
    exit 0
  fi
fi

# tmux reruns this about once a second per pane and redraws every client whenever the
# text changes, which then reruns it: a changing CPU figure kept the tabs redrawing
# several times a second. Reuse the last text for 10s so the text changes at most that often.
cache=${XDG_CACHE_HOME:-$HOME/.cache}/tmux-sysload/local
now=$(date +%s)
stamp=$(head -n 1 "$cache" 2>/dev/null)
if [ $((now - ${stamp:-0})) -lt 10 ]; then
  tail -n +2 "$cache"
  exit 0
fi

io=
case $(uname) in
Darwin)
  # iostat is far lighter than top; its first sample averages since boot, so take the
  # second, one second later. The idle percent is the fourth field from the end (before the 3 load averages).
  cpu=$(iostat -C -c 2 -w 1 | awk 'END {printf "%d", 100 - $(NF - 3)}')
  mem=$(memory_pressure -Q | awk '/free percentage/ {sub("%", "", $NF); print 100 - $NF}')
  # user files live on the Data volume; the read-only system volume at / reports misleading usage
  vol=/System/Volumes/Data
  ;;
*)
  cpu_sample() { awk '/^cpu / {t = 0; for (i = 2; i <= NF; i++) t += $i; print t, $5 + $6}' /proc/stat; }
  # Field 10 of /sys/block/<disk>/stat is io_ticks: milliseconds the disk had I/O in flight.
  # loop, ram and zram devices are not physical disks.
  io_sample() { awk 'FILENAME !~ /\/(loop|ram|zram)/ {print FILENAME, $10}' /sys/block/*/stat 2>/dev/null; }
  a=$(cpu_sample)
  io_before=$(io_sample)
  sleep 1
  b=$(cpu_sample)
  io=$(printf '%s\n%s\n' "$io_before" "$(io_sample)" | awk '
    !($1 in before) {before[$1] = $2; next}
    {seen = 1; ms = $2 - before[$1]; if (ms > busiest) busiest = ms}
    END {if (seen) printf "%d", (busiest > 1000 ? 100 : busiest / 10)}')
  cpu=$(echo "$a $b" | awk '{dt = $3 - $1; di = $4 - $2; printf "%d", (dt > 0 ? (dt - di) * 100 / dt : 0)}')
  mem=$(awk '/^MemTotal/ {t = $2} /^MemAvailable/ {a = $2} END {printf "%d", (t - a) * 100 / t}' /proc/meminfo)
  vol=/
  ;;
esac
# prints free space in GB, then free percent
set -- $(df -Pk "$vol" | awk 'NR == 2 {printf "%d %d", $4 / 1048576, $4 * 100 / $2}')
disk=$1
disk_free_pct=$2

# red (Tide's failure color) at 90% memory used or under 10% disk free;
# #8787AF restores the segment color set in tmux.conf
red='#[fg=#D70000]'
base='#[fg=#8787AF]'
mem_color=$base
[ "$mem" -ge 90 ] && mem_color=$red
disk_color=$base
[ "$disk_free_pct" -lt 10 ] && disk_color=$red
text=$(printf 'c%s%% %sm%s%%%s %s%sG%s' "$cpu" "$mem_color" "$mem" "$base" "$disk_color" "$disk" "$base")
[ -n "$io" ] && text="$text io$io%"
mkdir -p "${cache%/*}"
printf '%s\n%s' "$(date +%s)" "$text" >"$cache.$$" && mv "$cache.$$" "$cache"
printf '%s' "$text"
