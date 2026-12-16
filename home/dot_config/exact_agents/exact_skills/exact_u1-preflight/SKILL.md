---
name: u1-preflight
description: Check Snapmaker U1 jobs before printing or restarting, including TakeHelm and Snapmaker Orca slices. Verify spool colors, tool assignments, supports, bed heat, leveling and dynamic flow calibration. Read only.
---

# Check a Snapmaker U1 print

Run before each start or restart. For an active job, report its current state.
Use the authorized printer and the exact sliced file. If either is unavailable,
identify the missing evidence. This check never controls the printer or grants device access.

## Match the job to the printer

- Read Moonraker with GET requests to the confirmed U1 address.
  Query these objects together at the following path.

  `/printer/objects/query?webhooks&print_stats&pause_resume&heater_bed&bed_mesh&print_task_config&filament_detect&filament_feed%20left&filament_feed%20right`

- Check readiness, filename, layer, errors and any active or paused job.
  Confirm a clear, seated plate from a current view or the operator before starting.
  Check the camera timestamp. A completed job can still occupy the bed.
- For uploaded files, compare SHA-256 against the reviewed export.
  Fetch the URL-encoded file path under `/server/files/gcodes/`.
  Check `printer_model`, nozzle size and plate type against the intended setup.
  Recheck after any reslice, file replacement, spool change or cancellation.

## Trace the colors

1. Get the intended colors for each part from the approved design or slicer preview.
   Inspect actual extrusion moves by object and active tool, including painted details.
   Exclude priming, purging and the tower from part colors.
2. For each used tool Tn, read entry n in `print_task_config.extruder_map_table`.
   The entry is the zero-based physical tool index. Add one for the displayed slot.
   Ignore unused trailing entries. Resolve missing or unexpected mappings before passing.
3. Compare the sliced tool's `filament_colour` and `filament_type` with that slot's
   `filament_color_rgba` and `filament_type`. Compare RGB without the trailing alpha.
   Check `filament_exist`, feeder detection, load state and errors.
   Report each tool, part, slot, expected color, printer label and material.
4. Saved labels alone cannot prove physical color. Compare reliable spool readings
   or the operator's current confirmation. Treat unknown RFID data as unknown.
   Flag mismatches even when the palette contains every required color.

## Check the print settings

- Match `enable_support` and actual support paths to the approved choice.
  A selected support style can remain in the file with supports disabled.
- Check first-layer and later bed targets against the material and plate profile.
  Inspect executable M140 and M190 commands and any overrides.
  Compare live `heater_bed.target` and `temperature` during heating and printing.
  An idle bed can have a zero target.
- Verify `print_task_config.auto_bed_leveling` and the startup leveling sequence.
  For dynamic flow, check `flow_calibrate` and `flow_calib_extruders` for every
  used toolhead, plus the sliced calibration calls. Check both features are on
  unless the user requested otherwise. Cancellation can reset both switches.
- Report enabled, running and completed separately. Use fresh printer messages
  from `/server/gcode_store` and current job evidence for actual execution.
  An existing mesh, pressure advance value or calibration command alone proves no new calibration.

## Report

Keep network addresses, hostnames, device identifiers and local paths private.
Use the printer model and job basename in reports. Redact identifying details from evidence.

Give the filename, printer state, slot comparison and settings with any mismatches first.
Mark missing evidence as unverified. Withhold a passing result for any mismatch or unknown.
After a separately authorized start, recheck the active filename, mapping, flags and heat.
Never start, pause, resume, cancel, upload or change settings from this skill.
