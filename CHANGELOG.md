# Changelog

Release summaries use relevant non-merge commit subjects from the source push; dates use that commit's committer date. If no useful summary exists, release preparation fails instead of publishing a generic entry.

## [0.9.9] - 2026-12-06

- Fix secondary camera access snapshots

## [0.9.8] - 2026-12-06

- Move release notes to changelog; Fix Brazilian Portuguese translation accents

## [0.9.7] - 2026-12-06

- Add optional secondary camera photos; remove legacy Cursor configuration.

## [0.9.6] - 2026-12-06

- Add automatic HACS releases, Agents Skills compatibility, and localized integration translations.

## [0.9.5] - 2026-11-26

- Remove redundant dark logo variants; let Hassfest use the light logos as fallback.

## [0.9.4] - 2026-11-26

- Remove the final duplicate brand image flagged by Hassfest.

## [0.9.3] - 2026-11-26

- Fix logo dimensions and remove duplicate brand images to pass Hassfest validation.

## [0.9.2] - 2026-11-26

- Use Tuya Cloud OpenAPI credentials for stream allocation, run snapshot mtime reads in the executor, and remove the personal device ID from config strings.

## [0.9.1] - 2026-11-18

- Fix empty access-granted photos by resolving `bucket` and `path` through `movement-configs`, retrying Cloud album access, and checking records/`initiative_message` before stream fallback.

## [0.9.0] - 2026-11-18

- Prefer the Cloud event cover (album / face recognition) over the live stream for access, alarm, and doorbell photos.

## [0.8.2] - 2026-11-17

- Submit the release to the catalog after HACS and Hassfest validation; 0.8.1 had fixed the HTTP dependency.
