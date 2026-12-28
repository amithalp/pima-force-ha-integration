# PIMA Force 1.22.1

This patch fixes temporary zone bypass and restore on PIMA FORCE firmware
that rejected the previous command format with `Param NA`. Home Assistant
reads back the panel's state before reporting success.

Thanks to @yossiat for reporting the failure, obtaining the corrected command
format from PIMA support, and verifying bypass and restore on FORCE firmware
3.00.09 while disarmed. The maintainer also verified both operations on a
disarmed panel running JSON Interface 2.3.

See [#7](https://github.com/amithalp/pima-force-ha-integration/issues/7) and
[#8](https://github.com/amithalp/pima-force-ha-integration/issues/8).

## Upgrade

Update PIMA Force through HACS and restart Home Assistant. For manual
installations, follow the [manual installation instructions](https://github.com/amithalp/pima-force-ha-integration/blob/v1.22.1/README.md#manual-installation).
