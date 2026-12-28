# Changelog

All notable changes to the PIMA Force Home Assistant integration will be
documented in this file. Versions follow semantic versioning.

## 1.22.2

- Refresh bypass switch labels when a panel reports its zone names at startup.
  Each panel updates only its own switches. See
  [#11](https://github.com/amithalp/pima-force-ha-integration/issues/11).

## 1.22.1

- Use PIMA's single-zone write format for temporary zone bypass and restore.
  The integration still reads back the panel state before reporting success.
  See [#7](https://github.com/amithalp/pima-force-ha-integration/issues/7) and
  [#8](https://github.com/amithalp/pima-force-ha-integration/issues/8).
- Bypass and restore were verified with the panel disarmed on FORCE firmware
  3.00.09 by the reporter and on JSON Interface 2.3 by the maintainer.

## 1.22.0

### Hebrew text encoding

- Decode valid UTF-8 panel text before falling back to legacy Windows-1255.
- Preserve JSON-escaped Unicode, English labels and undecodable original bytes.
- Apply decoding to zone names, user names and command rejection messages.
- Add regressions for both wire encodings, fragmented UTF-8 characters and
  two panels reporting Hebrew names in different encodings simultaneously.
- Fixes garbled Hebrew text reported in [issue #6](https://github.com/amithalp/pima-force-ha-integration/issues/6).

### Multiple physical panels

- Allow independent config entries with separate accounts, codes and TCP ports.
- Reject duplicate accounts and listener ports during setup/reconfiguration.
- Scope all internal event subscriptions and new entity IDs to their panel.
- Preserve the existing installation's entity IDs through an idempotent minor
  config-entry migration; do not rewrite entity or device registry records.
- Register shared actions once and route by `config_entry_id`. Reject ambiguous
  calls when multiple panels are configured, including offline/disabled panels.
- Keep other panels and shared actions available during entry unload/failure.
- Verify the incoming account before sending credentials; reject wrong-account
  frames without ACK, state processing or command correlation.
- Add configuration, lifecycle, entity-isolation and real local TCP tests.
- The maintainer used the multi-panel build for about two months without
  reported issues.

## 1.21.3 - Current siren status recovery

- Request physical siren status with ID 2201 on startup, reconnect, and after
  siren commands, following PIMA's supplied output-status document.
- Decode external/internal sirens from positions 1/2; accept only 0 and 1.
- Preserve confirmed state on empty/invalid responses and ignore unrelated
  output pages. Keep event 770 updates and controlled-output 2301 queries.
- Maintainer verified manual control of both sirens and automatic Off state
  recovery after two HA restarts on 2026-10-23.

## 1.21.2 - Siren state confirmation

- Show sirens as unknown until a status value or physical output event confirms
  their state after startup or reconnect.
- Preserve confirmed siren state when the panel returns an empty status reply,
  including an Off event received before the command's status refresh.
- Preserve unknown states in Home Assistant instead of converting them to Off.
- Add regression coverage for empty replies and physical siren transitions.

## 1.21.1 - Last triggered zone name refresh

- Refresh the last triggered zone sensor when panel zone names finish loading,
  replacing a temporary number such as `Zone 6` with its configured name.
- Keep the numeric zone ID in the sensor's `zone` attribute.

## 1.21.0 - Quiet alarm state and stale-connection detection

- Stop copying `last_seen` and `last_heartbeat` onto alarm-control-panel
  entities. Dedicated diagnostic sensors continue to expose both timestamps.
- Prevent panel keepalives accompanying zone activity from republishing an
  unchanged alarm state to Home Assistant subscribers.
- Suppress a second identical alarm state produced when the authoritative
  partition refresh confirms an arm/disarm event already received from PIMA.
- Add a 12-minute all-traffic watchdog. A connected panel that sends no JSON
  frame during that period is marked disconnected and its stale TCP session is
  closed so it can reconnect.
- Preserve immediate zone updates, real alarm/partition transitions, connection
  transitions, timestamp sensors and stable entity IDs.
- Add regression coverage for alarm metadata, watchdog timeout, single
  disconnect emission and watchdog reset by ordinary panel traffic.

## 1.20.0 - Community release

- Prepared the authorized `amithalp/pima-force-ha-integration` community
  repository with updated project metadata and joint attribution.
- Added complete Home Assistant installation, configuration, entity, safety,
  troubleshooting, privacy and release documentation.
- Restricted public release material to the Home Assistant integration, tests,
  fixtures and directly related documentation.
- Documented all completed physical tests and the remaining controlled-output
  and multi-partition hardware validation boundaries.

## 1.19.0 - Native entity naming

- Removed duplicated `PIMA` prefixes from the alarm, siren, output and
  additional-partition entity names.
- Adopted Home Assistant device-relative naming while preserving every stable
  unique ID and existing entity-registry association.
- Confirmed the current release scope as one PIMA panel per HA instance and
  documented native HA zone device-class customization.

## 1.18.0 - Self-healing fault state

- Reconcile active faults on later panel heartbeats so a restore missed during
  a power or network outage cannot leave stale trouble state indefinitely.
- Added a `pima.refresh_faults` action for an immediate authoritative `2250`
  refresh without reloading the integration.
- Corrected communication-fault labels so the protocol path byte is not shown
  as a misleading device number such as `#4`.

## 1.17.0 - Confirmed bypass and live configuration refresh

- Verify zone bypass writes against the subsequent `2150` response and report
  commands acknowledged but not applied by the panel.
- Refresh discoverable panel configuration after CID `306`, including zone and
  user names, without overwriting Home Assistant name customizations.
- Avoid update calls for bypass entities that remain disabled in Home Assistant.
- Document real-panel behavior for temporarily bypassed and permanently
  disabled zones.

## 1.16.1 - Test-package correction

- Show PIMA arming buttons as normal device controls instead of configuration
  entities.
- Avoid writing HA state for disabled bypass entities before they are added to
  Home Assistant.

## 1.16.0 - Controls and release preparation

- Added standard Home Assistant buttons for Home 1-4 and Shabbat.
- Added panel-confirmed per-zone bypass switches, disabled by default for
  safety.
- Added contribution, security and pull-request guidance.
- Excluded local iterative test ZIP files from source control.

## 1.15.0 - Release preparation

- Declared the integration explicitly as a Home Assistant hub.
- Added the real-panel compatibility boundary to the documentation.
- Added unit tests and compilation checks to the validation workflow.
- Added an explicit public-release checklist and provenance blocker.

## 1.14.0 - Reliable startup baseline

- Added reliable JSON stream framing and duplicate-event protection.
- Added ACK/NAK correlation, timeouts, and connection-loss handling.
- Added independent partition state and Home 1-4/Shabbat commands.
- Added panel trouble, fault pagination, zone bypass, sirens, and outputs.
- Added config flow, device registry, diagnostics, and English/Hebrew strings.
- Added persistent alarm-trigger and arm/disarm audit information.
- Added configurable Home Assistant zone presentation using generic `opening`
  entities and per-entity **Shown as** overrides.
- Serialized and paced startup requests, with bounded fault-query retries.
- Added sanitized real-panel fixtures and 52 automated tests.
