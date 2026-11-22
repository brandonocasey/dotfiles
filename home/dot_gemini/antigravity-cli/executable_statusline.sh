#!/usr/bin/env bash
# Antigravity CLI (agy) status line script, modeled after ~/.claude/statusline-command.sh.

input=$(cat 2>/dev/null || echo '{}')
now=${EPOCHSECONDS:-$(date +%s)}

# Read all needed fields from the agy JSON payload in one jq call.
cwd="" email="" model_raw="" model_id="" effort_raw=""
ctx_used_pct_raw="" ctx_remaining="" ctx_total="" term_width="" quota_json=""
eval "$(printf '%s' "$input" | jq -r '
  def s: if . == null then "" else tostring end | @sh;
  "cwd=\(.workspace.current_dir // .cwd | s)",
  "email=\(.email | s)",
  "model_raw=\(.model.display_name // .model.id | s)",
  "model_id=\(.model.id | s)",
  "effort_raw=\(.model.effort | s)",
  "ctx_used_pct_raw=\(.context_window.used_percentage | s)",
  "ctx_remaining=\(.context_window.remaining_percentage | s)",
  "ctx_total=\(.context_window.context_window_size | s)",
  "term_width=\(.terminal_width | s)",
  "quota_json=\(.quota // {} | tojson | @sh)"
' 2>/dev/null)"

account_name="${email%%@*}"

# --- Git branch & status ---
[ -z "$cwd" ] && cwd="$PWD"
git_info=""
git_status=""
git_root_name=""
git_top=""
repo_url=""
if cd "$cwd" 2>/dev/null &&
  git_dirs=$(git --no-optional-locks rev-parse --path-format=absolute --git-dir --git-common-dir 2>/dev/null); then
  common_dir=${git_dirs#*$'\n'}
  git_top=$(git --no-optional-locks rev-parse --show-toplevel 2>/dev/null)
  branch=$(git --no-optional-locks branch --show-current 2>/dev/null)
  [ -z "$branch" ] && branch="detached"
  git_info="$branch"

  if [ -n "$common_dir" ]; then
    if [ "$(basename "$common_dir")" = ".git" ]; then
      git_root_name=$(basename "$(cd "$common_dir/.." 2>/dev/null && pwd -P)")
    else
      git_root_name=$(basename "$common_dir" .git)
    fi
  fi

  repo_url=$(git --no-optional-locks config --get-regexp '^remote\..*\.url$' 2>/dev/null |
    awk '$1 == "remote.origin.url" { u = $2; exit } !u { u = $2 } END { print u }' |
    sed -E -e 's#^(git\+)?ssh://([^@/]*@)?([^:/]+)(:[0-9]*)?/#https://\3/#' \
      -e 's#^git://([^/]+)/#https://\1/#' \
      -e '\#://#!s#^([^/:@]+@)?([^/:]+):/?#https://\2/#' \
      -e 's#^(https?://)[^@/]*@#\1#' \
      -e 's#(\.git)?/*$##' \
      -e '\#^https?://[^/]+/.#!d')

  default_branch=$(git --no-optional-locks symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null)
  default_branch="${default_branch#origin/}"
  if [ -n "$default_branch" ]; then
    [ "$git_info" = "$default_branch" ] && git_info=""
  else
    case "$git_info" in master | main | develop | dev) git_info="" ;; esac
  fi

  if [ -n "$git_top" ]; then
    git_status=$(git -C "$git_top" --no-optional-locks status --porcelain=v2 --branch --show-stash 2>/dev/null | awk '
      /^# branch\.ab / { ahead = substr($3, 2); behind = substr($4, 2) }
      /^# stash / { stash = $3 }
      /^u / { conflicted++ }
      /^[12] / { if (substr($2, 1, 1) != ".") staged++; if (substr($2, 2, 1) != ".") unstaged++ }
      /^\? / { untracked++ }
      function add(sym, n) { if (n + 0) out = out " " sym n }
      END {
        add("⇣", behind); add("⇡", ahead); add("*", stash); add("~", conflicted)
        add("+", staged); add("!", unstaged); add("?", untracked)
        print substr(out, 2)
      }')
  fi
fi

# --- Model name (compact, e.g. "Gemini 4 Neon (Low)" -> "G4 Neon") ---
[ -z "$model_raw" ] || [ "$model_raw" = "null" ] && model_raw="agy"
# If effort wasn't provided separately, check for trailing "(Low)"/"(Medium)"/"(High)" etc.
if [ -z "$effort_raw" ] && [[ $model_raw =~ \(([A-Za-z]+)\)$ ]]; then
  effort_raw="${BASH_REMATCH[1]}"
fi
model=$(printf '%s' "$model_raw" | sed -E \
  -e 's/[[:space:]]*\([^)]*\)$//' \
  -e 's/^Gemini[[:space:]]+/G/' \
  -e 's/^Claude[[:space:]]+//' \
  -e 's/[[:space:]]+/ /g')

# --- Effort level (single letter; x for max, e for xhigh/extra) ---
effort=""
case "$effort_raw" in
  low|LOW|Low)                     effort="l" ;;
  medium|MEDIUM|Medium|med)        effort="m" ;;
  high|HIGH|High)                  effort="h" ;;
  xhigh|XHIGH|xHigh|XHigh|extreme) effort="e" ;;
  max|MAX|Max)                     effort="x" ;;
  "")                              effort="" ;;
  *)                               effort=$(printf '%s' "$effort_raw" | cut -c1 | tr '[:upper:]' '[:lower:]') ;;
esac

# --- Color picker for a used% value (green <65, yellow 65-79, red >=80) ---
color_for_pct() {
  local used=${1%.*}
  if [ "$used" -ge 80 ]; then printf '31'
  elif [ "$used" -ge 65 ]; then printf '33'
  else printf '32'
  fi
}

# --- Format a reset timestamp as a short countdown from now ---
countdown_str() {
  awk -v r="$1" -v n="$now" -v dim="$rl_dim" '
  BEGIN{
    DAYS = "\033[" dim "38;5;141m"; HOURS = "\033[" dim "38;5;43m"; MINS = "\033[" dim "38;5;111m"
    d = r - n
    if (d < 0) d = 0
    if (d >= 86400)     out = DAYS sprintf("%dd%02dh", int(d / 86400), int(d % 86400 / 3600)) "\033[0m"
    else if (d >= 3600) out = HOURS sprintf("%dh%02dm", int(d / 3600), int(d % 3600 / 60)) "\033[0m"
    else if (d >= 600)  out = MINS int(d / 60) "m\033[0m"
    else                out = MINS sprintf("%dm%02ds", int(d / 60), d % 60) "\033[0m"
    printf "%s", out
  }'
}

# --- Elapsed budget time, skipping daily downtime (same as Claude Code statusline) ---
dt_start=${STATUSLINE_DOWNTIME_START:-00:00}
[[ $dt_start =~ ^([01]?[0-9]|2[0-3]):[0-5][0-9]$ ]] || dt_start=00:00
dt_tz=$(date +%z)
dt_off=$(( ${dt_tz:0:1}1 * (10#${dt_tz:1:2} * 3600 + 10#${dt_tz:3:2} * 60) ))
dt_awk_vars=(-v off="$dt_off" -v ds="$(( 10#${dt_start%%:*} * 3600 + 10#${dt_start##*:} * 60 ))"
  -v dh="${STATUSLINE_DOWNTIME_HOURS:-6}")
elapsed_awk='
  function down(x,  y, q, m) {
    y = x + off - ds; q = int(y / 86400); if (q * 86400 > y) q--
    m = y - q * 86400
    return q * dl + (m < dl ? m : dl)
  }
  function elapsed(r, n, w,  a, A) {
    dl = dh * 3600; if (dl > 86400) dl = 86400
    if (w <= 86400 || dl <= 0) return w - (r - n)
    A = w - (down(r) - down(r - w))
    if (A <= 0) return w - (r - n)
    a = (n - (r - w)) - (down(n) - down(r - w))
    return w * a / A
  }'

# --- Draw a 35-cell usage gauge: "<bar><tab><pct>%<tab><gap>" ---
pace_gauge() {
  awk -v p="$1" -v r="$2" -v n="$now" -v w="$3" -v t="$4" -v c="$5" -v dim="$rl_dim" \
    "${dt_awk_vars[@]}" "$elapsed_awk"'
  function zone(x) { return x > red ? 31 : x > yellow ? 33 : 0 }
  BEGIN {
    K = w / (w > 86400 ? 86400 : 3600)
    N = 35; cw = 100 / N
    for (k = 1; k < K; k++) cut[int(k * N / K + 0.5)] = 1
    pre = "\033[" dim
    e = elapsed(r, n, w)
    if (e < 0) e = 0
    if (e > w) e = w
    pace = 100 * e / w
    s = 100 * t / w
    b = int((e >= w ? w - 1 : e) / t) * s
    yellow = b + s; red = b + 2 * s
    u = int(p * N / 100 + 0.5)
    if (u > N) u = N
    full = u == N
    c = 32
    if (full) c = 31
    else if (u > 0 && zone(cw * (u - 0.5))) c = zone(cw * (u - 0.5))
    out = ""
    for (i = 0; i < N; i++) {
      last = (i + 1) in cut
      x = cw * (i + 0.5)
      z = full ? 31 : zone(x)
      if (i < u) { out = out "\033[0m" pre (last ? "2;" : "") (z ? z : 32) "m▇"; continue }
      tc = x < pace ? 84 : z == 31 ? "78;38;38" : z == 33 ? "74;66;30" : 56
      split(tc ";" tc ";" tc, v, ";")
      k = last ? 22 : 0
      out = out "\033[0m" pre "38;2;" v[1] - k ";" v[2] - k ";" v[3] - k "m▇"
    }
    out = out "\033[0m"
    d = p - pace
    d = d < 0 ? -int(-d * 10 + 0.5) / 10 : int(d * 10 + 0.5) / 10
    gap = d > 0 ? pre c "m▲" sprintf("%.1f", d) "%" : d < 0 ? pre c "m▼" sprintf("%.1f", -d) "%" : pre "38;5;245m0.0%"
    printf "%s\t%s%sm%d%%\033[0m\t%s\033[0m", out, pre, c, int(p + 0.5), gap
  }'
}

rate_seg() {
  local reset=$1 pct=$2 window=$3 step=$4 seg="" p c
  if [ -n "$reset" ] && [ "$reset" != "null" ]; then
    seg=$(countdown_str "$reset")
  fi
  if [ -n "$pct" ]; then
    p=$(awk -v p="$pct" 'BEGIN{printf "%.1f", int(p * 10 + 0.5) / 10}')
    if [ -n "$window" ] && [ -n "$step" ] && [ -n "$seg" ]; then
      c=$(awk -v p="$pct" -v r="$reset" -v n="$now" -v w="$window" -v t="$step" \
        "${dt_awk_vars[@]}" "$elapsed_awk"' BEGIN {
        e = elapsed(r, n, w)
        if (e < 0) e = 0
        if (e >= w) e = w - 1
        s = 100 * t / w
        b = int(e / t) * s
        print (p >= 100 || p > b + 2 * s ? 31 : p > b + s ? 33 : 32)
      }')
      seg="$seg"$'\t'"$(pace_gauge "$pct" "$reset" "$window" "$step" "$c")"
    elif [ -n "$seg" ]; then
      c=$(color_for_pct "$p")
      seg=$(printf '%s\033[%s38;5;245m:\033[0m\033[%s%sm%s%%\033[0m' "$seg" "$rl_dim" "$rl_dim" "$c" "$p")
    else
      c=$(color_for_pct "$p")
      seg=$(printf '\033[%s%sm%s%%\033[0m' "$rl_dim" "$c" "$p")
    fi
  fi
  printf '%s' "$seg"
}

align_gauges() {
  printf '%s\n' "$@" | LC_ALL=C awk -F '\t' '
  function vis(s) { gsub(/\033\[[0-9;]*m/, "", s); gsub(/[\200-\277]/, "", s); return length(s) }
  function rpad(s, i) { return s sprintf("%*s", m[i] - vis(s), "") }
  function lpad(s, i) { return sprintf("%*s", m[i] - vis(s), "") s }
  { line[NR] = $0 }
  NF == 5 { for (i = 1; i <= 5; i++) if (vis($i) > m[i]) m[i] = vis($i) }
  END {
    for (k = 1; k <= NR; k++) {
      if (split(line[k], f, "\t") != 5) { print line[k]; continue }
      print rpad(f[1], 1) " " lpad(f[2], 2) " " rpad(f[3], 3) " " lpad(f[4], 4) " " lpad(f[5], 5)
    }
  }'
}

# --- Context window usage ---
ctx_used_pct=""
if [ -n "$ctx_used_pct_raw" ] && [ "$ctx_used_pct_raw" != "null" ]; then
  ctx_used_pct=$(awk -v u="$ctx_used_pct_raw" 'BEGIN{printf "%.1f", int(u * 10 + 0.5) / 10}')
elif [ -n "$ctx_remaining" ] && [ "$ctx_remaining" != "null" ]; then
  ctx_used_pct=$(awk -v r="$ctx_remaining" 'BEGIN{printf "%.1f", int((100 - r) * 10 + 0.5) / 10}')
fi

ctx_label=""
if [ -n "$ctx_total" ] && [ "$ctx_total" != "null" ] && [ "$ctx_total" != "0" ]; then
  ctx_label=$(awk -v t="$ctx_total" 'BEGIN{
    if (t+0 >= 1000000) { v = sprintf("%.1f", t/1000000); sub(/\.0$/, "", v); printf "%sM", v }
    else printf "%dk", int(t/1000 + 0.5)
  }')
fi

# --- LAN IP (shown outside tmux; in tmux, set @agent_addr pane option) ---
lan_ip() {
  local host=""
  host=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{ for (i = 1; i < NF; i++) if ($i == "src") { print $(i + 1); exit } }')
  [ -z "$host" ] && host=$(hostname -I 2>/dev/null | awk '{ print $1 }')
  printf '%s' "$host"
}
plain_text() {
  printf '%s' "$1" | sed -E $'s/\033\\[[0-9;]*m//g; s/\033\\]8;;[^\a]*\a//g'
}

srv_ip=$(lan_ip)
srv_seg=""
if [ -n "$TMUX_PANE" ]; then
  if [ -n "$srv_ip" ]; then
    { srv_tmux_cmd=$(sh "$HOME/.config/tmux/scripts/tmux-client.sh" 2>/dev/null || command -v tmux) &&
      "$srv_tmux_cmd" set-option -p -t "$TMUX_PANE" @agent_addr "#[fg=magenta]$srv_ip"; } </dev/null >/dev/null 2>&1 &
  fi
elif [ -n "$srv_ip" ]; then
  srv_seg=$(printf '\033[35m@.IP@\033[0m')
fi

# --- Assemble line 1 ---
sep=$(printf '\033[38;5;245m|\033[0m')

who_seg=""
[ -n "$account_name" ] && who_seg=$(printf '\033[38;5;247m%s\033[0m' "$account_name")

if [ -n "$effort" ]; then
  model_seg=$(printf '\033[34m%s\033[0m\033[35m%s\033[0m' "$model" "$effort")
else
  model_seg=$(printf '\033[34m%s\033[0m' "$model")
fi

parts="$model_seg"
[ -n "$srv_seg" ] && parts="$srv_seg$sep$parts"
[ -n "$who_seg" ] && parts="$who_seg$sep$parts"

ctx_seg=""
if [ -n "$ctx_used_pct" ]; then
  c=$(color_for_pct "$ctx_used_pct")
  ctx_seg=$(printf '\033[%sm%s%%\033[0m' "$c" "$ctx_used_pct")
  [ -n "$ctx_label" ] && ctx_seg=$(printf '%s\033[38;5;245m:\033[0m%s' "$ctx_label" "$ctx_seg")
fi
[ -n "$ctx_seg" ] && parts="$parts$sep$ctx_seg"

dir_base="$git_root_name"
if [ -z "$dir_base" ]; then
  if [ "$cwd" = "$HOME" ]; then dir_base=HOME; else dir_base=$(basename "$cwd" 2>/dev/null); fi
fi
loc_path=${git_top:-$cwd}
loc_path=${loc_path//%/%25}
loc_link="file://${loc_path// /%20}"
loc_seg=""
[ -n "$dir_base" ] && loc_seg=$(printf '\033]8;;%s\a\033[32m%s\033[0m\033]8;;\a' "${repo_url:-$loc_link}" "$dir_base")
if [ -n "$git_info" ]; then
  loc_seg=$(printf '%s\033[38;5;245m#\033[0m\033]8;;%s\a\033[97m%s\033[0m\033]8;;\a' "$loc_seg" "$loc_link" "$git_info")
fi
[ -n "$git_status" ] && loc_seg=$(printf '\033[36m%s\033[0m %s' "$git_status" "$loc_seg")
[ -n "$loc_seg" ] && parts="$parts$sep$loc_seg"

# Fit IP address to terminal width
cols="${term_width:-$COLUMNS}"
if [ -n "$srv_ip" ]; then
  srv_full=${parts//@.IP@/$srv_ip}
  srv_vis=$(plain_text "$srv_full")
  case $cols in
    '' | *[!0-9]*) parts=${parts//@.IP@/.${srv_ip##*.}} ;;
    *)
      if [ "${#srv_vis}" -le "$cols" ]; then
        parts=$srv_full
      else
        parts=${parts//@.IP@/.${srv_ip##*.}}
      fi
      ;;
  esac
fi

# --- Quota gauges (lines 2+): only the active model's group (up to 2 bars) ---
quota_pat="gemini"
case "${model_raw,,} ${model_id,,}" in
  *argon*)                        quota_pat="argon" ;;
  *claude* | *gpt* | *sonnet* | *opus* | *haiku* | *fable*) quota_pat="3p|claude|gpt" ;;
esac

rl_dim=""
raw_gauges=()
while IFS=$'\t' read -r q_key q_rem q_sec; do
  [ -n "$q_key" ] || continue
  q_used=$(awk -v r="$q_rem" 'BEGIN{printf "%.2f", (1 - r) * 100}')
  q_reset=""
  [ -n "$q_sec" ] && q_reset=$((now + ${q_sec%.*}))
  # Infer window & step from bucket name or reset_in_seconds.
  q_win="" q_step=""
  case "$q_key" in
    *week* | *7d* | *wtu*) q_win=604800; q_step=21600 ;;
    *day* | *24h*)         q_win=86400;  q_step=3600 ;;
    *5h*)                  q_win=18000;  q_step=900 ;;
    *)
      if [ -n "$q_sec" ]; then
        q_s=${q_sec%.*}
        if [ "$q_s" -gt 86400 ]; then q_win=604800; q_step=21600
        elif [ "$q_s" -gt 18000 ]; then q_win=86400; q_step=3600
        else q_win=18000; q_step=900
        fi
      fi
      ;;
  esac
  seg=$(rate_seg "$q_reset" "$q_used" "$q_win" "$q_step")
  if [ -n "$seg" ]; then
    q_lbl=$(printf '\033[38;5;245m%s\033[0m' "$q_key")
    raw_gauges+=("${q_lbl}"$'\t'"${seg}")
  fi
done < <(printf '%s' "$quota_json" | jq -r --arg pat "$quota_pat" '
  [ to_entries[]
    | select(.value.disabled != true and .value.remaining_fraction != null) ]
  | sort_by(.value.reset_in_seconds // 999999999)
  | (map(select(.key | test($pat; "i"))) | if length > 0 then . else empty end) // .
  | .[:2][]
  | "\(.key)\t\(.value.remaining_fraction)\t\(.value.reset_in_seconds // "")"
' 2>/dev/null)

gauges=""
if [ "${#raw_gauges[@]}" -gt 0 ]; then
  aligned=$(align_gauges "${raw_gauges[@]}")
  while IFS= read -r g; do
    [ -n "$g" ] && gauges="$gauges\n$g"
  done <<< "$aligned"
fi

printf '%b' "$parts$gauges"
