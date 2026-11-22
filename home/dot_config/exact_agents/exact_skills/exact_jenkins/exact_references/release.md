# Release a hive package

- Job: `hive-jwp-releaser`, at `/job/hive-jwp-releaser` or
  `/view/hive-gitlab/job/hive-jwp-releaser`. Ignore the similar
  `jenkins-hive-jwp-releaser`.
- Parameters, sent with `buildWithParameters 'K=v&K2=v2'`:
  - `JWP_RELEASER_NPM_VERSION`: the version to publish, for example `1.6.11-jwp.1`.
  - `JWP_RELEASER_DIRECTORY`: the package path, for example `packages/hlsjs-jwp`.
  - `JWP_RELEASER_DRY_RUN`: `true` for a dry run.
  - `JWP_RELEASER_CUSTOM_PARAMS`: optional, for example `PLAYER_VERSION:8.51.11`.
- Read the current parameter list first:
  `GET /job/hive-jwp-releaser/api/json?tree=property[parameterDefinitions[name,defaultParameterValue[value]]]`.
- Order:
  1. Confirm the MR is merged and the version is not already published.
  2. Start a dry run (`JWP_RELEASER_DRY_RUN=true`) and read its console log.
  3. Only when the dry-run log shows success, start the real build with the same
     parameters and `JWP_RELEASER_DRY_RUN=false`. Otherwise stop and report the failing lines.
  4. Confirm the build number by checking `lastBuild` actions/parameters match the
     submitted version and dry-run flag, then wait in a background command (never a
     foreground sleep loop) until `building:false`.
  5. Check `npm view <pkg> dist-tags --prefer-online` on both registries
     (`https://npm-registry.longtailvideo.com/` and the GitLab package registry).
     Registry metadata can lag; if the version is missing, recheck after about 30 s
     in a background command.
- Each start needs approval unless the user asked for that release.
- Follow-up tickets and fix versions: [ticket](../../ticket/SKILL.md).
