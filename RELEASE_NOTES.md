# PIMA Force 1.22.2

Bypass switches now show their panel's zone names as soon as the names finish
loading at startup. Each panel refreshes its own switch labels.

Thanks to @yossiat for reporting and testing the naming fix in
[#11](https://github.com/amithalp/pima-force-ha-integration/issues/11). The
regression test checks that both panels' labels update independently without
waiting for a zone state change.

## Upgrade

Update PIMA Force through HACS and restart Home Assistant. For manual
installations, follow the [manual installation instructions](https://github.com/amithalp/pima-force-ha-integration/blob/v1.22.2/README.md#manual-installation).
