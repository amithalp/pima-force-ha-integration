# Multi-panel test build — 1.22.0b1

This is a development build, not a published stable release. The stable
baseline remains 1.21.3. Install only when ready for the acceptance checks below.

## Prepare the second panel

| Setting | Existing panel | Second panel |
|---|---|---|
| JSON-capable firmware | Keep current working firmware | Install/enable JSON firmware |
| MOKED destination IP | Current Home Assistant address | Same Home Assistant address |
| Destination TCP port | Keep current value, for example 5001 | Different unused port, for example 5002 |
| Account number | Keep current number | Different number |
| User code | Keep current code | A dedicated privileged user on this panel |
| Reporting | Keep working settings | Match JSON/event reporting, including Zone/output status |

Enter credentials privately in Home Assistant. The numeric codes need not be
different; accounts and listener ports must be different. Each panel needs a
network path to HA. For another site, use a routed private connection such as
a VPN; do not expose the alarm listener directly to the public internet.

If the working panel uses `HA_IP:5001`, configure the second panel to use
`HA_IP:5002` and enter port `5002` in its HA entry. Confirm the HA IP from
the working panel's current MOKED settings. The integration's default `10006`
is only a default; there is no need to change working ports.

If HA runs in a container with published ports, expose the second TCP port as
well. Check host/network firewalls. Follow [the panel guide](PANEL_SETUP_HE.md)
for the remaining MOKED settings. Record each panel's model, firmware and JSON
interface version for the compatibility report.

## Install and check the original panel first

1. Create and retain a full Home Assistant backup, including configuration,
   before installing this build. Keep the separate stable 1.21.3 code backup.
2. Extract `pima-integration-test-v1.22.0b1.zip`. Its top-level `pima` folder
   replaces `/config/custom_components/pima`. Restart HA.
3. Do not delete or recreate the original integration entry. It upgrades in
   place and retains legacy entity unique IDs. Existing entity IDs, device
   customizations, entity-based automations and historical references should
   remain unchanged; verify this in your installation before proceeding.
4. Confirm the original panel reconnects, zones update, siren states recover
   and ordinary controls work as before. No automatic siren test is needed.
5. Add PIMA Force again through Settings → Devices & services → Add integration.
   Enter the second account, code and listener port. The panel initiates its
   connection and may take its normal retry interval to connect.
6. Rename the two entries/devices, for example Home alarm and Office alarm.

## Actions and event automations

PIMA buttons, alarm entities, sirens and switches operate on their own panel.
For custom `pima.*` actions, select **Panel** in the action editor. The YAML
field is `config_entry_id`, not the numeric PIMA account. Use the selector to
choose the correct entry.

```yaml
action: pima.arm_home_2
data:
  config_entry_id: YOUR_OFFICE_CONFIG_ENTRY_ID
  partition: 1
```

Untargeted custom actions still work with one configured panel. After adding
a second, update existing untargeted `pima.*` calls to select the original
panel explicitly. They fail rather than guess when two panels exist, even if
one is unloaded, disconnected or disabled. Invalid/unavailable targets fail.

For automations listening directly to `pima_*` bus events, filter their
`event_data.config_entry_id` to avoid reacting to both panels. Event names
and existing payload fields remain; this additional field identifies origin.
Existing entity-targeted automations do not need new targets.

## Hardware acceptance — pending

- [ ] Upgrade the existing installation; confirm no duplicate entities or
      changed entity IDs, lost customizations or lost historical references.
- [ ] Add the second panel; confirm both devices have separate zones,
      partitions, diagnostics, outputs and disabled-by-default controls.
- [ ] Open/close the same zone number on each panel separately. Only the
      corresponding panel's sensor and diagnostics should change.
- [ ] Use an agreed safe arm/disarm sequence on each panel. Only the selected
      physical panel should react. Check both standard controls and a custom
      action with an explicit Panel selection.
- [ ] Where suitable, verify one temporary bypass per panel and restore it.
      Never leave a test bypass active. Siren activation is not required.
- [ ] Disconnect/reconnect one panel. Only its connection and entity availability
      should change. The other panel must still respond to commands.
- [ ] Reload/disable one integration entry. The other's controls and explicitly
      targeted custom actions should continue working.
- [ ] Restart HA with both panels configured; verify state and entity continuity.
- [ ] Check that untargeted custom actions fail with two entries, including
      when one entry is disabled. Add explicit targets to existing automations.
- [ ] Record HA version, both firmware/JSON versions and test outcomes without
      publishing codes, accounts, addresses or private zone/user names.

## Roll back

The most complete rollback is to restore the full HA backup made before this
test. It restores both code and HA configuration to the single-panel setup.

For a code-only rollback on an upgraded original installation, first remove
the newly added second entry while this beta is installed. Then replace the
entire `custom_components/pima` folder with the saved 1.21.3 package and
restart HA. Leave the original entry in place. Do not run 1.21.3 with two PIMA
entries; its state and action handling only supports one. Code-only rollback
does not restore configuration/history/customizations from a full HA backup.

## Automated checks

```sh
python -m pip install -r tests/requirements.txt
python -m compileall -q custom_components/pima tests
python -m unittest discover -s tests -v
```

Tests use real protocol servers, real Voluptuous schemas, lightweight HA API
doubles and two real local TCP listeners. They cover port/account conflicts,
legacy-ID preservation, entity/event/command isolation, action routing and
setup/unload failures. They do not run HA Core itself. CI is configured for
Python 3.13 and 3.14 plus HACS and hassfest; those remote checks must pass before
publishing. Local execution currently uses the bundled Python 3.12 runtime.

Local validation on 2026-11-01: **93 tests passed**, compilation passed and
`git diff --check` passed. Remote CI and all hardware acceptance boxes above
remain pending.
