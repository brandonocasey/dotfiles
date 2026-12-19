# CLI tools for cleanup

Prefer installed tools. Verify local help and cleanup semantics before use; tools do
not replace ownership, active-process, content, merge, or approval checks.

- **Disk inventory:** use the first installed tool in this order: `dust`, `gdu`,
  `ncdu`, then the fallback. Stay on one filesystem, never dereference symlinks, and
  cap output. Send scan errors to `"$err"`, a file in the task scratch directory, and
  report its line count. Use depth 1 for a full-disk first pass.
  - `dust` (quick summary): `dust -x -d 2 -n 30 -b -P <path> 2>>"$err"`. Its JSON
    (`-j`) is a capped snapshot with human-readable size strings, so do not treat it as a full scan.
  - `gdu` (saved full scan): `gdu -x -n <path>`; ncdu-compatible JSON: `gdu -x -o <file>.json <path>`.
    Homebrew coreutils installs GNU `du` as `gdu`, and Homebrew's real tool is then
    `gdu-go`. Use `gdu-go` when present. Otherwise use `gdu` only if
    `gdu --version` names gdu, not GNU coreutils.
  - `ncdu`: export without the UI: `ncdu -1xo- <path> > <file>.json`.
  - Fallback: `du -xh -d 2 <path> 2>>"$err" | sort -rh | head -30` for directories;
    `find <path> -xdev -type f -size +500M -exec ls -lh {} + 2>>"$err" | sort -k5 -rh | head -30`
    for large files. `df` reports capacity and free space.
  - Save JSON scans in the task scratch directory. Never run interactive TUIs (`ncdu`
    browser, interactive `gdu`, `dua`, `diskonaut`); they need a human at the keyboard.
- **Docker:** use `docker system df` to read usage. Before proposing a prune, explain
  exactly what it removes. Never include volumes; the main skill's container rules apply.
- **Worktrees:** use `git worktree list --porcelain -z` for discovery and follow
  [agent-resources.md](agent-resources.md) for qualification and removal. `git worktree
  prune` removes stale administrative records, not checkout contents; dry-run and verify
  missing mounts first.
- **Rust build outputs:** installed `cargo clean` supports `--dry-run` and explicit
  `--manifest-path`/`--target-dir`. Resolve the effective target directory (configuration,
  environment, hook overrides) and preview each inactive target independently. The default
  clean deletes the whole target directory, including executables and reports placed there;
  use it only when that entire scope qualifies, and never substitute it for a
  partial-intermediates approval. Check the whole owning worktree for active consumers before
  preview and removal.
- **Caches and sessions:** prefer each producer’s supported operations, such as
  `ccache --clear` and `codex delete --force <UUID>`, only within verified approved scope.
  Inspect installed help rather than assuming every compiler cache supports clearing.

## Large-item candidates

Read when drilling into large entries or classifying top consumers. Each item still
needs the main skill's qualification, preview, and approval; a running producer makes
it `needs review`, never a reason to kill it.

- **Compiler caches (sccache, ccache, Go):** a cache sitting at its size cap only
  refills after clearing, so offer a lower cap (`SCCACHE_CACHE_SIZE`, `ccache -M`)
  alongside and mark a clear `needs review`.
- **Package download caches & package managers:** npm, yarn, pip, uv, pnpm, Cargo,
  Homebrew (`brew cleanup`), `apt clean`. Gradle's `caches/` and downloaded Maven
  artifacts only — never their settings, credentials, or locally installed artifacts.
  `needs review`: pnpm and Gradle stores, Flatpak runtimes, Android SDK system images
  and AVDs.
- **Project builds & inactive worktrees:** `target`, `.cache/target`, `node_modules`,
  `dist`, `.venv`, `Pods`, `.dart_tool`, Xcode `DerivedData`, and Playwright/test
  results in task scratch; inactive worktree outputs are often larger than all landed
  worktrees together.
- **Browser automation & Linux `/tmp` leftovers:** automation downloads/profiles; on
  Linux `/tmp`, entries owned by the user with nothing open (`FileSystemWritableStream-*`,
  `puppeteer_dev_chrome_profile-*`, `node-compile-cache`, test dirs a crashed run left).
- **Container images & Linux journals:** Docker dangling images and build cache by exact
  ID (an image kept by a stopped container is not dangling); Linux journals
  (`journalctl --vacuum-size=<size>`).
- **Old versions of self-updating tools:** keep the version the launcher points to
  (`~/.local/share/cursor-agent/versions`, mise `http-tarballs`, old Codex releases).
- **Agent scratch & backups:** task scratch under `~/.cache/agents/scratch` and Claude
  Code scratchpads under `~/.cache/claude-tmp` (both top-level files and
  `<uid>/<project>/<session>` dirs) — `agt`'s sweeps wait 30 days, so entries older than
  7 days with no open file are candidates. Worktree backups and manual restore points
  under `~/.local/state/agents/backups` are **`needs review`** (never auto-pruned;
  backups hold tracked files only since `agt` 0.35.0, though older ones may hold large
  copies); inspect with `agt worktree backups` and remove only named approved entries
  with `agt worktree backups delete <id> --yes` (agt 0.50.1 or newer).
- **App caches:** `~/Library/Caches/<bundle-id>` (macOS) or `~/.cache/<app>` (Linux),
  never offline downloads, logins, profiles, or databases. Check the app is not running
  with `pgrep -fl '[n]ame'`; remove the one directory, not `~/Library/Caches`. If the
  app runs, ask the user to quit it.
- **Temp leftovers (macOS):** list entries one level under the user temp sibling
  directories, not the root: `ls -la "$(getconf DARWIN_USER_TEMP_DIR)../X"` (and `../C`,
  `../T`). `*.code_sign_clone` is a browser updater's copy of the app. It qualifies when
  its browser and updater are not running and no process holds it open:
  `lsof -nP 2>/dev/null | rg -F <entry-name>`. The browser recreates it on update.
- **iOS simulators:** read-only: `xcrun simctl list devices` and per-device size with
  `du -sk ~/Library/Developer/CoreSimulator/Devices/<UDID>`. `xcrun simctl delete
  unavailable` removes only devices the current Xcode cannot run. `xcrun simctl delete
  <UDID>` removes one device and its data; list only shutdown devices, and name each
  UDID, device name, runtime, and size in the preview. Runtimes:
  `xcrun simctl runtime list`; remove one with `xcrun simctl runtime delete <id>`
  only on a named approval. Xcode `DerivedData` is a regenerable cache.
- **Trash:** show contents/purpose and note emptying cannot be undone.

## Nix cleanup

- **Host store.** Identify the local store and its filesystem. Use
  `nix-store --gc --print-roots` and `nix-store --gc --print-dead` to inventory roots
  and unreachable store paths. Measure the unreachable candidates on their filesystem.
  Account for shared blocks and hard links when estimating recovery.
- **Store removal.** Keep live roots, profiles, and system generations. Record
  what Nix may need to download or rebuild. Recheck the approved paths against
  the same store's dead list before removal. Use `nix-store --delete <approved-path> ...`
  for a named subset. Use `nix-store --gc` only with store-wide approval.
  Preserve Nix's liveness checks and let Nix manage the store files.
- **Rollbacks.** Classify old profile and system generations as `needs review`.
  List the specific profile and generations before seeking separate approval.
  Removing a generation removes its rollback point. Avoid
  `nix-collect-garbage -d` in a cache cleanup. It removes old generations across
  profiles before collecting the store.
- **Docker BuildKit.** Inventory the selected local builder with
  `docker buildx du --builder <builder> --verbose`. Match Nix layers and cache
  mounts to their producing build recipe. Check each record's use, sharing, and
  dependents. Preview exact builder and record IDs, reported size, and rebuild cost.
  Recheck each ID before using
  `docker buildx prune --builder <builder> --filter 'id=<id>' --filter 'inuse!=true' --filter 'shared!=true'`.
  Re-query the IDs after pruning. Layer sizes may exceed actual recovery.
- **Docker volumes.** Report named Nix volumes as `needs review`. Check each
  volume against running and stopped containers and the producer's configuration.
  Keep persistent stores and unknown contents. Volume removal needs separate
  approval naming the volume and its lost contents. Use Docker's volume command
  for an approved volume.

## Scan roots and coverage

Read when choosing full-disk scan roots, listing temp/trash/snapshot locations, or
explaining a gap between the scan total and `df`.

- Full-disk scan roots:
  - Linux: scan `/` on one filesystem, which skips `/proc`, `/sys`, `/dev`, and `/run`.
    Scan separately mounted `/home`, `/var`, or `/data` as their own roots.
  - macOS: scan `/System/Volumes/Data`, not the sealed read-only system volume at `/`,
    which firmlinks to it.
  - WSL: scan the Linux filesystem. Windows drives under `/mnt/<letter>` are a separate
    scan; mention them and scan them only on request.
- Temp: `/tmp`, `/var/tmp`, `$TMPDIR` when set, and on macOS `/private/var/folders`.
  On macOS these overlap: `/tmp` and `/var/tmp` link into `/private`, and
  `$TMPDIR` sits inside `/private/var/folders`. Count each once. Temp roots hold live
  sockets, locks, and running apps' and agents' working files. Swap and sleep images
  are `/private/var/vm` on macOS.
- Current user's trash only: `~/.Trash` and `/Volumes/<name>/.Trashes/<uid>` on
  macOS; `${XDG_DATA_HOME:-~/.local/share}/Trash`, `<mount>/.Trash/<uid>`, and
  `<mount>/.Trash-<uid>` on Linux.
- macOS local snapshots: `tmutil listlocalsnapshots <mount>` for each APFS volume.
  `tmutil` lists no sizes, so report size unknown. Deleting one removes that restore
  point; the command is `tmutil deletelocalsnapshots <date>`.
- Many permission errors under `~/Library`, `~/.Trash`, or other protected macOS folders
  mean the terminal app lacks Full Disk Access. Tell the user to grant it in System
  Settings > Privacy & Security > Full Disk Access. Do not work around it.
- Gaps between the scan total and `df` used space:
  - unreadable directories;
  - deleted files still held open (Linux: `lsof +L1`);
  - macOS local snapshots, and APFS purgeable space, which scanners cannot see;
  - other mounts skipped by the one-filesystem limit;
  - ext4 root-reserved blocks;
  - Linux journals (`journalctl --disk-usage`).
