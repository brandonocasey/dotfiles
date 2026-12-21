---
name: snapmaker-u1-review
description: Check Snapmaker U1 jobs before printing or restarting, including TakeHelm and Snapmaker Orca slices. Verify spool colors, tool assignments, supports, prime tower waste, bed heat, leveling and dynamic flow calibration. Read only.
---

# Check a Snapmaker U1 print

Run before each start or restart. For an active job, report its current state.
Work offline with the exact slice and existing evidence supplied for this job.
Never contact a device, fetch a URL or run embedded commands.
Mark missing or stale evidence unverified.

## Match the job to the printer

- Before starting, use the pending Orca print dialog or prepared job options
  for mapping, leveling and flow. Idle settings may describe defaults or a previous job.
  If pending choices are unavailable, leave them unverified.
- After starting, use a fresh, matching job status capture.
  Compare its `print_task_config` with the pending choices.
  Check `print_stats`, `webhooks` and `pause_resume` for state and errors.
- Check readiness, filename, layer, errors and any active or paused job.
  Confirm a clear, seated plate from a current view or the operator before starting.
  Check the camera timestamp. A completed job can still occupy the bed.
- For uploaded files, compare SHA-256 against the reviewed export.
  Use the supplied printer copy or its recorded digest.
  Check `printer_model`, nozzle size and plate type against the intended setup.
  Recheck after any reslice, file replacement, spool change or cancellation.

## Trace the colors

1. Get the intended colors for each part from the approved design or slicer preview.
   Inspect actual extrusion moves by object and active tool, including painted details.
   Exclude priming, purging and the tower from part colors.
2. For each used tool Tn, use its pending physical slot before starting.
   During printing, read entry n in `print_task_config.extruder_map_table`.
   The entry is the zero-based physical tool index. Add one for the displayed slot.
   Ignore unused trailing entries. Resolve missing or unexpected mappings before passing.
3. Compare the sliced tool's `filament_colour` and `filament_type` with that slot's
   `filament_color_rgba` and `filament_type`. Compare RGB without the trailing alpha.
   Check `filament_exist`, feeder detection, load state and errors.
   Report each tool, part, slot, expected color, printer label and material.
4. Saved labels alone cannot prove physical color. Compare reliable spool readings
   or the operator's current confirmation. Treat unknown RFID data as unknown.
   Flag mismatches even when the palette contains every required color.

## Plan materials and repeat prints

- Compare each spool's remaining usable weight with the sliced grams assigned
  to its slot, including supports, tower and purge. Count each contribution once.
  Flag shortfalls and mark unknown quantities unverified. A filament sensor
  confirms presence only.
- For multiple jobs, group compatible palettes and keep shared colors in the
  same slots where possible. Respect assembly order and fit tests. List the
  swaps needed between jobs.
- Before repeating an assembly, recommend checking one complete example for
  fit, movement, strength, finish and support removal. Reuse proven clearances
  under comparable conditions. Retest affected joints after changes to scale,
  orientation, material or process.
- Include a reusable summary of confirmed results by model and filament in the
  report. Record nozzle, layer height, orientation, clearances, support settings
  and observed outcomes. Distinguish printed results from slicer estimates.

## Check assembly and support removal

- For an assembly or fit test, trace each joint from one part to the next in the
  source model. Check the sliced parts list for every required mating piece,
  including small clips, inserts and adapters. Identify any pieces the user
  already has. Flag missing pieces before recommending a print or changing a fit.
- On every plate, check support coverage and removal together for each part.
  Trace how to grip, break away and extract each support through the available
  openings. Flag trapped sections and contact that could damage thin walls,
  lettering or mating surfaces. Check the top and bottom gaps, side clearance
  and interface density against the sliced layers and prior removal results.
- Prioritize preventing sag wherever the underside affects fit. Start with a
  proven top gap for the same material and setup, otherwise use the profile
  default (0.20 mm for U1 Standard at 0.20 mm layers with a 0.4 mm nozzle).
  Check the actual gap in the exported layers. Improve removal access first.
  Do not recommend a wider gap or sparser interface on a fit surface without
  a printed test showing that the underside stays within the required clearance.
- If removal looks difficult, compare splitting supports into accessible
  sections. Verify the exported paths keep the sections separate
  through the support body and contact layers. Check every new gap for floating
  lines and adequate bridge anchors. Keep support under all areas that need it.
  Withhold a pass if coverage or a removal path remains unresolved. Report
  physical release and fit as unverified until tested.

## Check support and brim colors on every plate

- Check each part separately. Identify where it needs support from the orientation,
  first-layer contact, overhangs and unsupported islands. Compare a slice without
  supports when available. A clean slicer warning list alone does not prove printability.
  Distinguish an adhesion brim from a support tree and its contact interface.
- For each recessed ledge, slot or lip, trace the first underside paths along
  every edge. Check the layers below at the same XY positions for model material
  or support interface across the intended contact gap. For a bridge, check
  both anchors and whether the span is feasible for this material and setup.
  Support at the corners alone can leave whole sides printing in midair.
- If build-plate-only support cannot reach an edge, recommend allowing support
  to start on the part for that object. Check that it can be removed without
  damaging the mating surfaces. Compare the revised paths with the original.
  Report the part, edge and layer height above the bed for each gap. Withhold
  a pass until the slice shows adequate support or a viable bridge.
- Start with part brims off. Keep a brim only when the part needs extra adhesion.
  Check actual first-layer contact, narrow or isolated feet, leverage, material,
  bed surface and prior lifting. Height alone or a source preset is insufficient.
  Flag unnecessary brims and recommend removing them before reslicing.
  For each retained brim, name the part and explain the adhesion risk. Check
  support bases and the prime tower separately. Verify actual first-layer paths
  after slicing, including automatic brims. Do not assume a clean slice proves adhesion.
- Match the support body, interface and part brim to the supported part's color.
  Use black for black parts. For painted parts check the color at the contact surface.
  Flag a different color unless the user explicitly approved it for that contact.
- Trace positive extrusion moves for support, interface and brim separately from
  model walls, purge and tower paths. Use the object markers and XY location to
  identify the part. Brims can print before the first object marker. Map each tool
  to its physical slot and check the spool as above. Report every mismatched part,
  feature, tool and slot. Withhold a pass when attribution or color is unresolved.
- Automatic tool selection (0) can switch colors between layers. For a mismatch,
  recommend explicit per-object support and interface filaments, and check for
  flushing into supports. Check the first tool for brims separately. Keep needed
  adhesion and support. Recommend a matching first-layer order or separate plate
  when necessary. Require a new slice and repeat the path checks before passing.

## Check the print settings

- Choose layer height for the nozzle and detail. Compare finer layers on small
  features and curves with standard layers elsewhere. Weigh finish against time.
- Inspect seam placement and supported faces in the slice. Prefer hidden seams
  and keep support contacts off visible and mating surfaces where strength,
  bed adhesion and overhangs allow.
- For multiple objects, check whether the printer and slicer support cancelling
  one object. Recommend enabling it when available. Verify separate object
  labels and boundaries in the export before relying on selective cancellation.

- Match `enable_support` and actual support paths to the approved choice.
  A selected support style can remain in the file with supports disabled.
- Check first-layer and later bed targets against the material and plate profile.
  Inspect executable M140 and M190 commands and any overrides.
  Compare recorded `heater_bed.target` and `temperature` during heating and printing.
  An idle bed can have a zero target.
- Check the pending leveling and flow options against the startup sequence.
  During printing, verify `print_task_config.auto_bed_leveling` in the status capture.
  For dynamic flow, check `flow_calibrate` and `flow_calib_extruders` for every
  used toolhead, plus the sliced calibration calls. Check both features are on
  unless the user requested otherwise. Cancellation can reset both switches.
- Report enabled, running and completed separately. Use fresh printer messages
  in the supplied log for actual execution.
  Stored values and calibration commands alone cannot confirm a new calibration.

## Check ironing

Recommend leaving ironing off by default. Consider it only for large, visible,
flat top surfaces such as display bases, signs and nameplates. Limit it to the
selected surfaces or objects. Keep it off curved armor, faces, small weapons,
moving joints, sockets and fine multicolor details. Ironing cannot smooth
undersides or repair support marks.

Check the exported `ironing_type`, object overrides and actual ironing paths.
Flag passes across color boundaries or fit surfaces. Before recommending
ironing, compare the added print time with the untreated slice and check a
sample for smearing or ridges. Report the finish as unverified until printed.

## Compare prime tower settings

For the next multicolor test, keep the tower enabled and vary only prime volume.
Compare the approved slice with lower-volume slices of the same plate.
Use supplied results from the same slicer version, materials, mapping and layout.
Check the exported `prime_volume`, tower width, tool changes and actual tower paths.
Report tower grams, total grams and print time for each available slice.
Calculate savings against the baseline. Missing optional comparisons do not block print readiness.
The operator confirmed a successful 15 mm³ print on the two-color Generic PLA
Wither plate with gray swords and a test sleeve. At 30 mm tower width and
70 tool changes, lowering prime volume from 45 to 15 mm³ reduced estimated
tower use from 5.87 to 2.57 g and saved 7 min 6 s.

Recommend 15 mm³ for comparable U1 PLA jobs with the tower enabled.
Compare against the original slice when its prime volume exceeds 15 mm³.
Treat new material or color combinations as trials until physically verified.
With a 30 mm tower width and 15 mm³ filament minimum, one four-color PLA plate
used equal estimated time and filament at 15 and 5 mm³.
Check each filament’s `filament_minimal_purge_on_wipe_tower` before drawing conclusions.

Snapmaker’s U1 Multi-Color Printing Guide reports 5 mm³ for multi-tool ramming
with Snapmaker PLA. That test concerns `filament_multitool_ramming_volume`.
Other filaments may need more. Keep ramming and minimum purge settings fixed.

Recommend a candidate for the next print using measured savings and prior quality evidence.
If several settings yield equivalent savings, prefer the higher prime volume.
Treat unprinted settings as experimental. After each tool change, inspect the first model lines.
Compare them with the baseline for gaps, blobs and stray colors.
Check tower stability separately.
Recommend keeping the reduction only after physical results confirm clean transitions.
Otherwise recommend the last clean setting. Preserve the original profile.

## Report

Keep network addresses, hostnames, device identifiers and local paths private.
Use the printer model and job basename in reports. Redact identifying details from evidence.

Give the filename, printer state, slot comparison and settings with any mismatches first.
Mark missing evidence as unverified. Withhold a passing result for unresolved print readiness checks.
From a matching post-start capture, recheck the active filename, mapping, flags and heat.
Never start, pause, resume, cancel, upload or change settings from this skill.
