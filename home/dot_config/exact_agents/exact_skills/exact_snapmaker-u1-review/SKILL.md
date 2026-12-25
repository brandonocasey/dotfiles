---
name: snapmaker-u1-review
description: Check Snapmaker U1 jobs before printing or restarting, including TakeHelm and Snapmaker Orca slices. Verify spool colors and which spools to load, tool assignments, supports and their removal, walls printed over air, prime tower waste, bed heat, leveling and dynamic flow calibration. Also for parts that failed or came loose. Never controls the printer.
---

# Check a Snapmaker U1 print

Run before each start or restart. Use the quick start check when it applies,
otherwise the full review. For an active job, report its current state.
Work offline with the exact slice and existing evidence supplied for this job.
Never contact a device, fetch a URL or run embedded commands.
Mark missing or stale evidence unverified.

## Quick start check

When the user wants to start or restart a file that already passed a full
review, check only what can change after that review. The rest of the file
review would repeat the same answers.

The SHA-256 of the file to print must match the file that passed. A pass is a
full review's verdict of ready, or ready once listed items are confirmed, for
that hash. The latest verdict wins. A print of the file that failed, or had a
part fail or come loose, cancels every earlier pass, because the review missed
something. Look in this conversation and any supplied notes. Then search past
replies for the first 8 characters of the hash:

```sh
rg --no-filename -g '*.jsonl' '<hash8>' ~/.claude*/projects ~/.codex/sessions |
  jq -r 'select(.type == "assistant" or .payload.role? == "assistant") | .timestamp as $time
    | (.message.content? // .payload.content? // [])[]? | select(.text?)
    | "\($time) \(.text[:500])" | gsub("\n"; " ")' | sort | tail -n 8
```

This lists the start of each reply. Read the whole report before using it. To
print it, run the search again with this as its last line:

```sh
    | select($time == "<time>") | .text'
```

Do the full review when the file is new or resliced, when no earlier pass is
found, when a print failed since the last pass, or when the user asks for a
review instead of a start.

Check these, using the sections named:

1. File, printer state, errors and a clear, seated plate: **Match the job to the printer**.
2. Slot mapping, loaded colors and materials: **Trace the colors**, steps 2 to 4.
   Take each tool's part colors from the earlier report.
3. Enough filament on each spool: the first item in **Plan materials and repeat prints**.
4. Bed heat, leveling and dynamic flow: those items in **Check the print settings**.
5. Anything the earlier report left to confirm.

Skip the other sections for this start, even where they say every plate or
every figure. Use **Report**, call it a quick start check and say when the file
passed. Also say that you found no failed print of it since, so the user can
correct that.

## Put print reliability first

Never accept a higher risk of print failure to save filament. If reliability
is uncertain, keep the proven settings. Preserve needed supports, bed adhesion,
joint strength and fit. Avoid aggressive speed or layer-height changes.
Compare filament savings only among options with equivalent reliability.
A slicer estimate alone cannot establish that a change is safe to print.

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
  Compare the image modification time with the response time. An idle camera
  can return the last print's image. If a fresh view shows only the toolheads
  because the bed is lowered, get operator confirmation before starting.
- For uploaded files, compare SHA-256 against the reviewed export.
  Use the supplied printer copy or its recorded digest.
  Check `printer_model`, nozzle size and plate type against the intended setup.
  Recheck after any reslice, file replacement, spool change or cancellation.

## Run the slice checker

Run it on every new or changed export, with its project file when there is one:

```sh
python3 -I ~/.config/agents/skills/snapmaker-u1-review/scripts/slice_check.py <export.gcode> [<project.3mf>]
```

It only reads the two files. A 110 MB export can take a minute. It prints
the file hash, plate settings, object overrides, bed heat, filament and tool
changes, support contact and color, first-layer contact and paths over air.

- Trace every row in its two loose end lists, starting with objects marked
  `[no support]`. A loose end starts or stops in midair. Before passing,
  recommend support or a fix for each one, or explain why it will print. Then
  check the longest bridges and the most path over air.
- Do this even for parts with supports turned off. Padmé's sleeve arch on
  Plate 9 passed review that way, printed over open air and failed.
- It reports facts, not a verdict. It does not check support gaps, clearances,
  travel paths, infill, loose slivers, dropped details or midair runs under 1.5 mm.
- If its tool changes differ from the slicer's, a tool's grams differ by more
  than 0.1 g, or it cannot run, trace the paths another way and say so in the
  report. Startup priming explains a smaller difference.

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

## Rate support removal on display figures

One-piece figures have no fit surfaces, so removal matters as much as sag.
Rate every figure before printing and give the rating in the report before
the user approves the plate.

- Rate removal easy, slow or likely to break parts. Measure from the exported
  paths how much of the figure the supports touch or surround, and the
  thickness of each limb, hand, ankle, antenna and weapon they touch. Supports
  that wrap limbs on several sides, or touch parts under about 2 mm thick,
  rate as likely to break parts.
- Name the figures and spots that will be hardest. Do not call removal easy
  because the trunks are thick. The contact points decide it.
- For a slow or likely to break rating, compare in this order: another pose or
  model with limbs close to the body, a different orientation, a larger or
  smaller scale, then support settings. For several copies, recommend printing
  one first and removing its supports before the full plate.
- Flag any figure with support branches on most sides, even when each branch
  is needed. Name the figure and compare another support type.
- Compare support types before the other support settings. For small figures
  start with slim tree (`support_style = tree_slim`), then hybrid tree
  (`tree_hybrid`). In the U1 profile `default` with `tree(auto)` slices the
  same as `organic`. Check that arms, weapons and helmets keep their support,
  and look for branches standing on the figure's own base. A shorter interface
  length alone does not prove less contact, because the branch tips can touch
  the figure directly. Print one figure first when the type is new.
- Compare support settings one change at a time: threshold angle, side
  distance (`support_object_xy_distance`), interface spacing, interface layers,
  then top gap (`support_top_z_distance`). Check the actual gap in the exported
  layers, because it can round to whole layers.
- Reslice and compare support length, interface length, print time and any
  unsupported areas with the original. Looser settings can add support.
  Recommend a change only when contact drops and no area loses needed support.
  Call removal improved only after a printed test.
- Supports in the figure's own color hide leftover marks. Flag supports in
  another color that touch dark or painted areas.
- Include removal steps in the report: let the print cool, cut the trunks low
  and again halfway up, then twist off small pieces while holding the figure
  next to the cut. Start with the body and finish with hands, ankles and
  antennas. For PLA, warm water up to 50 °C can help. Hotter water can bend it.
- After printing, ask how removal went and record the result by model, size
  and settings in [past-plates.md](references/past-plates.md). Edit the file
  that `chezmoi source-path` prints for it, then apply that one file. The next
  apply erases edits made only to the installed copy.

## Group parts by color and height

When planning or revising a plate, group parts by color and similar height.
For each multicolor part, calculate each filament’s share of the model’s
extruded volume. Exclude supports, brims, purge and the prime tower from
these shares. Give the main color the most weight and place the part toward
its other color groups in proportion to their shares. Consider which colors
actually print together on each layer, including support and interface paths.

Preserve orientation, scale, clearances and room for the prime tower and
its base. Compare sliced travel overall and on layer one, print time, tool
changes and support contacts with the previous layout. Keep the proven
layout if grouping adds risk or gives no measurable benefit. Check bed
contact separately. Grouping does not increase first-layer contact.

## Check prime tower width and sparse layers

For jobs with a prime tower, use a 30 mm width and leave “No sparse layers”
disabled. Verify `prime_tower_width = 30` and `wipe_tower_no_sparse_layers = 0`
in both the project and exported G-code. Check the actual footprint including
ribs and brim when assessing clearance. Width and prime volume are separate
settings.

## Compare tower stability with part adhesion

Compare the tower’s height and actual first-layer contact with the smallest
parts and their support bases. Check the tower ribs, brim, bed surface and
material’s tendency to warp. Use the sliced extrusion paths to judge contact.
The outer footprint includes empty space. Keep the 5 mm tower brim for the
Star Wars figures even when individual parts print without brims.

Check repeated tool changes for buildup, blobs and nozzle strikes separately
from bed adhesion. Use print observations when available. A high change
count alone cannot predict failure. Report which parts appear most vulnerable
and how a loose tower could disrupt later tool changes and the rest of the
print. Mark physical stability unverified until observed.

## Optimize prime tower placement using color density

For each plate, map where each color prints on each layer. Include support
and interface paths. Give more weight to areas with frequent trips to and
from the tower. Use the actual departure and return points for each tool
change. A large single-color part may use a lot of filament with few trips.

Compare candidate positions with the current tower location. Hold the part
layout, tool order, tower size, brim, prime volume and flush settings fixed.
Check the full sliced tower footprint, including the brim, against the bed
edges, excluded areas, parts and supports. Check approach, wipe and return
paths for clearance around delicate parts, including nozzle lift and docking.

Treat distance estimates as preliminary. Before recommending a move, check
the resliced paths, first-layer contact, tower stability, total travel, print
time, tool changes and filament use. Keep the previous placement if the move
adds risk or provides no measurable benefit. Report any printer movements
that the exported paths cannot verify.

## Optimize tool-change order

Check which tools print each layer, including supports and interfaces.
Look for layers that could end with the first tool needed on the next
layer. Compare only supplied slices. With one slice, report potential
savings as unverified and leave the project unchanged. For a comparison,
verify that only the tool order above the first layer differs. Match the
plate, geometry, layout, slicer version, materials and all other settings,
including layer heights, first-layer order, physical spool mapping, prime
volume, tower and flush settings. If that match cannot be verified, report
the effect of tool order as unverified.

Verify the actual tool changes in the exported paths, excluding startup and
repeated selections of the same tool. Compare counts, tower grams, total
grams and print time with the previous slice. If the current order already
minimizes changes, keep it. Recheck part colors, support contacts, tower
clearance and first-layer paths before recommending a change. Keep the
previous slice if the trial offers no measured benefit.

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
- Look for slivers that print beside a part and never join it. Compare small
  painted details in the model with the paths at the same height, because the
  slicer can drop details about one line wide. Past plates had both faults.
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

## Check loose parts and replacements

- When a print failed, or a part failed or came loose, start the reply with
  `Print failed:`, the filename and the first 8 characters of its SHA-256. Any
  verdict comes after that line. The quick start check searches for that hash,
  and otherwise finds only the pass.
- For a part that came off the bed, compare its photo with the sliced outline,
  ball diameter, stem length and socket shape. Distinguish lookalikes by size.
  Record a photo match as tentative until measured or fitted.
- Check the actual first-layer contact and brim paths at that location.
  Inspect the cooled sheet for residue and check leveling. Separate adhesion
  loss from gaps after tool changes. A larger prime volume cannot hold down a part.
- Preserve the original project. For a replacement, verify its color, position,
  clearance, first and last extruding layers and the original parts list.
  Check the new export and its digest before starting it.
- For Star Wars figures, including one-piece ones, or the Minecraft skeleton, read
  [past-plates.md](references/past-plates.md).
- Check the executed file before describing any temperature or speed as proven.

## Check the print settings

- Choose layer height for the nozzle and detail. Compare finer layers on small
  features and curves with standard layers elsewhere. Weigh finish against time.
- Inspect seam placement and supported faces in the slice. Prefer hidden seams
  and keep support contacts off visible and mating surfaces where strength,
  bed adhesion and overhangs allow.
- For multiple objects, check whether the printer and slicer support cancelling
  one object. Recommend enabling it when available. Verify separate object
  labels and boundaries in the export before relying on selective cancellation.

- The settings block in the G-code lists plate-wide values only. Objects can
  override them, so read `Metadata/model_settings.config` in the project 3MF
  and check the paths. The droid plate listed support filament 1, but its
  objects used 2 and 4.
- Match `enable_support` and actual support paths to the approved choice.
  A selected support style can remain in the file with supports disabled.
- Check first-layer and later bed targets against the material and plate profile.
  Inspect executable M140 and M190 commands and any overrides.
  Compare recorded `heater_bed.target` and `temperature` during heating and printing.
  An idle bed can have a zero target.
- Check the pending leveling and flow options against the startup sequence.
  During printing, verify `print_task_config.auto_bed_leveling` in the status capture.
  For dynamic flow, check `flow_calibrate` and `flow_calib_extruders` for every
  used toolhead, plus the sliced calibration calls. Keep leveling enabled unless
  the user requests otherwise. Skip dynamic flow for a spool that printed
  successfully and stayed loaded in the same physical slot. Select each new,
  changed or unverified spool in use. Check the selection by physical slot
  after mapping the sliced tools. Enable dynamic flow only when at least one
  slot needs it. Recheck after cancellation because it can reset both switches.
- Report enabled, running and completed separately. Use fresh printer messages
  in the supplied log for actual execution.
  Stored values and calibration commands alone cannot confirm a new calibration.
  The startup sequence calls flow calibration for all four tools, even unused ones.

## Check first-layer speed

Keep the profile's first-layer speed unless a faster slice saves meaningful
time over the whole print. Compare the total times, not the first layer alone.
On the five-clone plate, going from 12.5 to 25 mm/s saved 10 minutes of
7 h 53 m, so the slow layer stayed. Look at support feet, the prime tower and
tool changes first.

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

For a requested prime-volume comparison, keep the tower enabled and vary only prime volume.
Compare the approved slice with lower-volume slices of the same plate.
Use supplied results from the same slicer version, materials, mapping and layout.
Check the exported `prime_volume`, tower width, tool changes and actual tower paths.
Report tower grams, total grams and print time for each available slice.
Calculate savings against the baseline. Missing optional comparisons do not block print readiness.
The operator confirmed a successful 15 mm³ print on the two-color Generic PLA
Wither plate with gray swords and a test sleeve. At 30 mm tower width and
70 tool changes, lowering prime volume from 45 to 15 mm³ reduced estimated
tower use from 5.87 to 2.57 g and saved 7 min 6 s.

The [Snapmaker U1 Multi-Color Printing Guide](https://wiki.snapmaker.com/en/snapmaker_u1/printing_guides/multi-color_printing_guide)
gives a typical prime tower purge volume of 40–60 mm³ in section 3.1.
Section 2.3 gives 15 mm³ as the default filament minimum for the first
tool change of each layer. This is separate from process `prime_volume`.

For the four-color Star Wars PLA figures, use 25 mm³ (`prime_volume = 25`),
the operator's choice. Do not flag it for being below the guide's range. Keep the tower enabled, purge in prime tower off
and flushing into supports off. Verify the exported settings on each plate.
The operator reported possible under-extrusion on Plate 2 at 15 mm³.
Check the first lines after tool changes before calling 25 mm³ successful.
If new colors start with gaps or smears, recommend 40 mm³ for the next plate.
If gaps persist throughout one color, check filament feed and nozzle flow
before recommending more priming.

Recommend 15 mm³ only for a comparable two-color Wither setup with proven clean transitions.
Compare each candidate with the original slice.
Treat new material or color combinations as trials until physically verified.
With a 30 mm tower width and 15 mm³ filament minimum, one four-color PLA plate
used equal estimated time and filament at 15 and 5 mm³.
Check each filament’s `filament_minimal_purge_on_wipe_tower` before drawing conclusions.

Snapmaker’s U1 Multi-Color Printing Guide reports 5 mm³ for multi-tool ramming
with Snapmaker PLA. That test concerns `filament_multitool_ramming_volume`.
Other filaments may need more. Keep ramming and minimum purge settings fixed.
The Generic PLA profile used for past plates exports 0.5 mm³.

Keep the last reliable prime volume when a reduction would add risk or lacks physical evidence.
For the Star Wars figures, use 25 mm³ as the baseline when evaluating filament savings.
Treat unprinted settings as experimental. After each tool change, inspect the first model lines.
Compare them with the baseline for gaps, blobs and stray colors.
Check tower stability separately.
Recommend keeping the reduction only after physical results confirm clean transitions.
Otherwise recommend the last clean setting. Preserve the original profile.

## Report

Keep network addresses, hostnames, device identifiers and local paths private.
Use the printer model and job basename in reports. Redact identifying details from evidence.

Start with one verdict: ready, ready once the listed items are confirmed, or not ready.
Only a `Print failed:` line goes before it.
Give the filename, SHA-256, printer state, slot comparison and settings with any mismatches first.
For all four slots, list what is loaded, what this job needs, and whether to keep, load or unload it.
Mark missing evidence as unverified. Withhold a passing result for unresolved print readiness checks.
From a matching post-start capture, recheck the active filename, mapping, flags and heat.
Never start, pause, resume, cancel, upload or change settings from this skill.
