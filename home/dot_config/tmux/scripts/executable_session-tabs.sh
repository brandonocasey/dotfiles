#!/bin/sh
# Lays out the session tabs of tmux.conf so they fill the client's whole width.
# One row, or two when one row would cut a name to fewer than 10 characters.
# Short names take only the room they need; longer names share the rest.
# For each client width in use it sets on every session:
#   @session_tab_rows    " <client width>=<row> ..."
#   @session_tab_widths  " <client width>=<tab cells> ..."
# and sets `status` to the number of rows. tmux.conf runs this on load, when a
# session is created, closed, or renamed, and when a client attaches, resizes, or
# switches session.
{
  tmux list-clients -F 'c #{client_width} #{client_activity} #{session_id}' 2>/dev/null
  # number, dot (always reserved, it comes and goes) and space, then the name
  tmux list-sessions -F 's #{session_id} #{n:#{E:@session_tab_label}}' 2>/dev/null | sed 's/^s \$/s /' | sort -k2n
} | awk '
  $1 == "c" && $2 > 0 { widths[$2] = 1; on[$4] = (on[$4] > $2 ? on[$4] : $2); if ($3 >= last) { last = $3; recent = $2 } }
  $1 == "s" { n++; id[n] = "$" $2; name[n] = $3; over[n] = length(n "") + 2 }

  # Share width among tabs a..b, one cell between tabs. Returns 0 when a name is
  # cut to fewer than 10 characters.
  function layout(a, b, width,    i, room, left, open, share, changed, ok) {
    room = width - (b - a); left = b - a + 1; ok = 1
    for (i = a; i <= b; i++) open[i] = 1
    do {
      changed = 0; share = int(room / left)
      for (i = a; i <= b; i++) if (open[i] && over[i] + name[i] <= share) {
        cell[i] = over[i] + name[i]; room -= cell[i]; left--; open[i] = 0; changed = 1
        if (!left) break
        share = int(room / left)
      }
    } while (changed && left)
    if (left) {            # the cut names share what is left
      share = int(room / left); if (share < 4) share = 4
      room -= share * left
      for (i = a; i <= b; i++) if (open[i]) {
        cell[i] = share + (room > 0 ? 1 : 0); room--
        if (cell[i] - over[i] < 10 && cell[i] - over[i] < name[i]) ok = 0
      }
    } else {               # every name fits: widen all tabs to fill the row
      left = b - a + 1; share = int(room / left); room -= share * left
      for (i = a; i <= b; i++) { cell[i] += share + (room > 0 ? 1 : 0); room-- }
    }
    return ok
  }

  END {
    if (!n || !recent) exit
    for (w in widths) {
      rows[w] = 1; half = n
      if (!layout(1, n, w + 0) && n > 1) {
        rows[w] = 2; half = int((n + 1) / 2)
        layout(1, half, w + 0); layout(half + 1, n, w + 0)
      }
      for (i = 1; i <= n; i++) {
        r[i] = r[i] " " w "=" (i > half ? 2 : 1)
        c[i] = c[i] " " w "=" cell[i]
      }
    }
    for (i = 1; i <= n; i++) {
      w = (id[i] in on) ? on[id[i]] : recent
      printf "set-option -t \047%s\047 @session_tab_rows \"%s \"\n", id[i], r[i]
      printf "set-option -t \047%s\047 @session_tab_widths \"%s \"\n", id[i], c[i]
      printf "set-option -t \047%s\047 status %s\n", id[i], (rows[w] == 2 ? "2" : "on")
    }
    print "refresh-client -S"
  }' | tmux source-file - 2>/dev/null
exit 0
