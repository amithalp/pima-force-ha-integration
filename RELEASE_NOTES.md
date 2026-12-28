# PIMA Force 1.22.0

Connect multiple physical PIMA Force panels to one Home Assistant
installation. Each panel has its own configuration entry, account number,
TCP listener port and entities. Upgrading preserves the original panel's
entity IDs.

Hebrew zone names, user names and panel rejection messages now decode UTF-8
with a Windows-1255 fallback for older panels. Thanks to @icebrg78 and @yossiat
for reporting and confirming the fix in [issue #6](https://github.com/amithalp/pima-force-ha-integration/issues/6).

## Upgrade

Update PIMA Force through HACS and restart Home Assistant. To connect another
panel, add PIMA Force again under **Settings → Devices & services** and use a
different account number and TCP listener port.

If you configure multiple panels, select **Panel** in automations that call
custom `pima.*` actions. For automations that subscribe directly to
`pima_*` events, filter by `config_entry_id` to identify the panel. See the
[multi-panel setup guide](https://github.com/amithalp/pima-force-ha-integration/blob/v1.22.0/docs/MULTI_PANEL_TESTING.md)
for setup and upgrade checks.

## Validation

The maintainer used the multi-panel build for about two months without
reported issues. Automated tests cover two simultaneous panel connections,
entity and command isolation, legacy entity IDs, and both Hebrew encodings.
