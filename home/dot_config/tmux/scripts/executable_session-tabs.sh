#!/bin/sh
# Lays out the session tabs of tmux.conf so they fill the client's whole width.
# One row, or two when one row would cut a name to fewer than 10 characters.
# Short names take only the room they need; longer names share the rest.
# For each client width in use it sets on every session:
#   @session_tab_rows   " <client width>=<row> ..."
#   @session_tab_names  " <client width>=<name cells> ..."
# and sets `status` to the most rows any client on that session needs. tmux.conf
# runs this on load, when a session is created, closed, or renamed, and when a
# client attaches, detaches, resizes, or switches session.
{
  tmux list-clients -F 'client #{client_width} #{client_activity} #{session_id}' 2>/dev/null
  # A name that is only a port shows a folder, which changes without a hook, so
  # it always gets at least 10 cells.
  tmux list-sessions -F 'session #{session_id} #{E:@session_tab_label_width} #{?#{!=:#{E:@session_tab_bare},},0,10}' 2>/dev/null |
    sed 's/^session \$/session /' | sort -k2n
} | awk '
  $1 == "client" && $2 > 0 {
    widths[$2] = 1
    viewers[$4] = viewers[$4] " " $2
    if ($3 >= latest) { latest = $3; recent_width = $2 }
  }
  $1 == "session" {
    count++
    session[count] = "$" $2
    label[count] = ($3 > $4 ? $3 : $4)
    prefix[count] = length(count "") + 2   # number, dot, space
  }

  # Gives each name that fits an equal share its full length. Sets `room` and
  # `waiting` to what is left for the names that do not fit.
  function place_short_names(first, last,    i, placed) {
    for (i = first; i <= last; i++) {
      if (placed_full[i] || prefix[i] + label[i] > int(room / waiting)) continue
      placed_full[i] = 1; placed = 1; waiting--
      cells[i] = prefix[i] + label[i]
      room -= cells[i]
      if (!waiting) return 0
    }
    return placed
  }

  # Adds an equal part of `room` to each tab, or only to the cut ones.
  function share_room(first, last, tabs, only_cut,    i, share, extra) {
    share = int(room / tabs); extra = room - share * tabs
    for (i = first; i <= last; i++) {
      if (only_cut && placed_full[i]) continue
      cells[i] += share + (extra > 0 ? 1 : 0); extra--
      if (cells[i] < prefix[i] + 2) cells[i] = prefix[i] + 2
    }
  }

  # Sizes the tabs of one row, with a one-cell bar between tabs.
  function layout_row(first, last, width,    i) {
    waiting = last - first + 1
    room = width - (last - first)
    for (i = first; i <= last; i++) { placed_full[i] = 0; cells[i] = 0 }
    while (place_short_names(first, last)) continue
    share_room(first, last, waiting ? waiting : last - first + 1, waiting > 0)
  }

  function names_too_short(    i, shown) {
    for (i = 1; i <= count; i++) {
      shown = cells[i] - prefix[i]
      if (shown < 10 && shown < label[i]) return 1
    }
    return 0
  }

  function layout(width,    i, row_end) {
    row_end = count
    layout_row(1, count, width)
    if (count > 1 && names_too_short()) {
      row_end = int((count + 1) / 2)
      layout_row(1, row_end, width)
      layout_row(row_end + 1, count, width)
    }
    rows[width] = (row_end < count) ? 2 : 1
    for (i = 1; i <= count; i++) {
      row_list[i] = row_list[i] " " width "=" (i > row_end ? 2 : 1)
      name_list[i] = name_list[i] " " width "=" (cells[i] - prefix[i])
    }
  }

  function rows_needed(viewer_widths,    i, total, list, most) {
    total = split(viewer_widths, list, " ")
    for (i = 1; i <= total; i++) if (rows[list[i]] > most) most = rows[list[i]]
    return most
  }

  END {
    if (!count || !recent_width) exit
    for (width in widths) layout(width + 0)
    for (i = 1; i <= count; i++) {
      target = "set-option -t \047" session[i] "\047 "
      needed = rows_needed(session[i] in viewers ? viewers[session[i]] : recent_width)
      print target "@session_tab_rows \"" row_list[i] " \""
      print target "@session_tab_names \"" name_list[i] " \""
      print target "status " (needed == 2 ? "2" : "on")
    }
    print "refresh-client -S"
  }' | tmux source-file - 2>/dev/null
exit 0
