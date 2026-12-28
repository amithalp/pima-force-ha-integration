DOMAIN = "pima"

PANEL_MANUFACTURER = "PIMA Electronic Systems"
PANEL_MODEL = "Force"
PANEL_NAME = "PIMA Force Alarm Panel"


def panel_device_info(account):
    """Return stable Home Assistant device-registry information for the panel."""
    return {
        "identifiers": {(DOMAIN, str(account))},
        "manufacturer": PANEL_MANUFACTURER,
        "model": PANEL_MODEL,
        "name": PANEL_NAME,
    }

DEFAULT_PORT = 10006

CONF_LEGACY_ENTITY_IDS = "legacy_entity_ids"


def panel_unique_id(server, legacy_id):
    """Keep upgraded installations' IDs; namespace newly configured panels."""
    if server.legacy_entity_ids:
        return legacy_id
    return f"pima_{server.account}_{legacy_id.removeprefix('pima_')}"


def listen_panel_event(hass, server, event_type, handler):
    """Subscribe only to events belonging to this configuration entry."""
    async def handle_event(event):
        if event.data.get("config_entry_id") == server.entry_id:
            await handler(event)

    return hass.bus.async_listen(event_type, handle_event)


def legacy_server(hass):
    """Resolve legacy platform loading only when there is one configured panel."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if len(entries) != 1:
        raise ValueError("Legacy PIMA platform setup requires exactly one panel")
    return hass.data[DOMAIN][entries[0].entry_id]

OPTYPE_ARM_AWAY = 12
OPTYPE_ARM_HOME1 = 13
OPTYPE_ARM_HOME2 = 14
OPTYPE_ARM_HOME3 = 15
OPTYPE_ARM_HOME4 = 16
OPTYPE_DISARM = 17
OPTYPE_OUTPUT_ON = 35
OPTYPE_OUTPUT_OFF = 36
OPTYPE_SHABBAT = 43

ARMING_SERVICES = {
    "arm_home_1": OPTYPE_ARM_HOME1,
    "arm_home_2": OPTYPE_ARM_HOME2,
    "arm_home_3": OPTYPE_ARM_HOME3,
    "arm_home_4": OPTYPE_ARM_HOME4,
    "arm_shabbat": OPTYPE_SHABBAT,
}
