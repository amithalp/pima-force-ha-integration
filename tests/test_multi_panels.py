"""Multi-panel behavior with real protocol servers and lightweight HA doubles.

These tests exercise integration callbacks and real Voluptuous schemas. They do
not replace a Home Assistant installation and two-panel hardware acceptance.
"""

import asyncio
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).parents[1]
if (ROOT / ".test-deps").exists():
    sys.path.insert(0, str(ROOT / ".test-deps"))

import voluptuous as vol
import yaml

import test_entity_metadata as entities
from custom_components.pima.const import ARMING_SERVICES, panel_unique_id
from custom_components.pima.server import PimaServer, PimaCommandError


class FlowAbort(Exception):
    pass


class ConfigFlow:
    """Minimal HA flow API; validation under test lives in the real flow."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    def __init__(self, entries=(), reconfigure=None):
        self.entries = list(entries)
        self.reconfigure = reconfigure
        self.unique_id = None

    def _async_current_entries(self):
        return self.entries

    async def async_set_unique_id(self, value):
        self.unique_id = value

    def _abort_if_unique_id_configured(self):
        if any(entry.unique_id == self.unique_id for entry in self.entries):
            raise FlowAbort("already_configured")

    def _abort_if_unique_id_mismatch(self):
        if self.unique_id != self.reconfigure.unique_id:
            raise FlowAbort("unique_id_mismatch")

    def _get_reconfigure_entry(self):
        return self.reconfigure

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_abort(self, **kwargs):
        return {"type": "abort", **kwargs}

    def async_update_reload_and_abort(self, entry, data_updates):
        entry.data.update(data_updates)
        return {"type": "abort", "reason": "reconfigure_successful"}


def module(name, **attrs):
    result = ModuleType(name)
    result.__dict__.update(attrs)
    return result


class ServiceValidationError(Exception):
    pass


class ConfigEntryNotReady(Exception):
    pass


def load_integration(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "custom_components" / "pima" / filename
    )
    result = importlib.util.module_from_spec(spec)
    result.__package__ = "custom_components.pima"
    spec.loader.exec_module(result)
    return result


config_entries_module = module(
    "homeassistant.config_entries", ConfigFlow=ConfigFlow,
    ConfigEntry=SimpleNamespace, SOURCE_IMPORT="import", ConfigFlowResult=dict,
)
cv = module(
    "homeassistant.helpers.config_validation",
    positive_int=vol.All(vol.Coerce(int), vol.Range(min=1)),
    string=str, port=vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
)
with patch.dict(sys.modules, {
    "homeassistant.config_entries": config_entries_module,
    "homeassistant.const": module("homeassistant.const", CONF_PASSWORD="password", CONF_PORT="port"),
    "homeassistant.core": module("homeassistant.core", HomeAssistant=SimpleNamespace),
    "homeassistant.helpers.config_validation": cv,
    "homeassistant.exceptions": module(
        "homeassistant.exceptions", ConfigEntryNotReady=ConfigEntryNotReady,
        ServiceValidationError=ServiceValidationError,
    ),
}), patch.object(entities.homeassistant, "config_entries", config_entries_module, create=True), patch.object(
    entities.helpers, "config_validation", cv, create=True
):
    integration = load_integration("custom_components.pima.integration_under_test", "__init__.py")
    flow_module = load_integration("custom_components.pima.flow_under_test", "config_flow.py")


class Entry:
    def __init__(self, entry_id, account, port, *, legacy=False, minor_version=2):
        self.entry_id = entry_id
        self.unique_id = str(account)
        self.version = 1
        self.minor_version = minor_version
        self.data = {"account": account, "password": "test-code", "port": port}
        if legacy:
            self.data["legacy_entity_ids"] = True
        self.unload_callbacks = []

    def async_on_unload(self, callback):
        self.unload_callbacks.append(callback)

    def add_update_listener(self, callback):
        return lambda: None


class Bus:
    def __init__(self):
        self.listeners = {}
        self.events = []
        self.tasks = []

    def async_listen(self, event_type, handler):
        self.listeners.setdefault(event_type, []).append(handler)
        return lambda: self.listeners[event_type].remove(handler)

    def async_fire(self, event_type, data):
        self.events.append((event_type, data))
        for handler in list(self.listeners.get(event_type, [])):
            self.tasks.append(asyncio.create_task(handler(SimpleNamespace(data=data))))

    async def flush(self):
        tasks, self.tasks = self.tasks, []
        if tasks:
            await asyncio.gather(*tasks)


class Services:
    def __init__(self):
        self.handlers = {}

    def async_register(self, domain, name, handler, schema):
        self.handlers[name] = (handler, schema)

    async def call(self, name, **data):
        handler, schema = self.handlers[name]
        await handler(SimpleNamespace(service=name, data=schema(data)))


def make_hass(entries):
    def update_entry(entry, **updates):
        for key, value in updates.items():
            setattr(entry, key, value)

    return SimpleNamespace(
        bus=Bus(), data={"pima": {}}, services=Services(),
        config_entries=SimpleNamespace(
            async_entries=lambda domain: list(entries),
            async_update_entry=update_entry,
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        ),
    )


def make_server(hass, entry):
    server = PimaServer(
        hass, entry.data["account"], entry.data["password"], entry.data["port"],
        entry_id=entry.entry_id, legacy_entity_ids=entry.data.get("legacy_entity_ids", False),
    )
    server.connected = True
    server.existing_partitions = {1}
    server.partition_states = {1: "disarmed"}
    server.zones = {1: {"name": "Door", "open": False}}
    server.installed_zones = 1
    server.faults_initialized = True
    return server


class FlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.first = Entry("home", 999001, 10006)
        self.second_data = {"account": 999002, "password": "private", "port": 10007}

    async def test_second_panel_can_be_added_and_named_independently(self):
        flow = flow_module.PimaConfigFlow([self.first])
        result = await flow.async_step_user(self.second_data)
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["title"], "PIMA Force 999002")
        self.assertEqual(flow.unique_id, "999002")
        self.assertNotIn("legacy_entity_ids", result["data"])

    async def test_duplicate_account_rejected_even_on_a_different_port(self):
        flow = flow_module.PimaConfigFlow([self.first])
        with self.assertRaisesRegex(FlowAbort, "already_configured"):
            await flow.async_step_user({**self.second_data, "account": 999001})

    async def test_port_conflict_returns_field_error_and_preserves_input(self):
        flow = flow_module.PimaConfigFlow([self.first])
        result = await flow.async_step_user({**self.second_data, "port": 10006})
        self.assertEqual(result["errors"], {"port": "port_in_use"})
        self.assertEqual(result["data_schema"]({"account": 999002, "password": "private"})["port"], 10006)

    async def test_reconfigure_preserves_legacy_flag_and_allows_own_port(self):
        self.first.data["legacy_entity_ids"] = True
        flow = flow_module.PimaConfigFlow([self.first], self.first)
        result = await flow.async_step_reconfigure({**self.first.data, "password": "changed"})
        self.assertEqual(result["reason"], "reconfigure_successful")
        self.assertTrue(self.first.data["legacy_entity_ids"])

    async def test_reconfigure_cannot_take_other_panels_port_or_account(self):
        second = Entry("office", 999002, 10007)
        flow = flow_module.PimaConfigFlow([self.first, second], second)
        result = await flow.async_step_reconfigure({**self.second_data, "port": 10006})
        self.assertEqual(result["errors"], {"port": "port_in_use"})
        with self.assertRaisesRegex(FlowAbort, "unique_id_mismatch"):
            await flow.async_step_reconfigure({**self.second_data, "account": 999001})

    async def test_yaml_import_preserves_original_entity_ids(self):
        flow = flow_module.PimaConfigFlow()
        result = await flow.async_step_import(self.first.data)
        self.assertTrue(result["data"]["legacy_entity_ids"])

    async def test_yaml_import_cannot_claim_used_port_or_second_legacy_namespace(self):
        flow = flow_module.PimaConfigFlow([self.first])
        conflict = await flow.async_step_import({**self.second_data, "port": 10006})
        self.assertEqual(conflict["reason"], "port_in_use")
        result = await flow.async_step_import(self.second_data)
        self.assertFalse(result["data"]["legacy_entity_ids"])

    async def test_migration_is_idempotent_and_leaves_existing_registry_untouched(self):
        entry = Entry("home", 999001, 10006, minor_version=1)
        hass = make_hass([entry])
        self.assertTrue(await integration.async_migrate_entry(hass, entry))
        self.assertTrue(entry.data["legacy_entity_ids"])
        self.assertEqual(entry.minor_version, 2)
        self.assertTrue(await integration.async_migrate_entry(hass, entry))
        self.assertTrue(entry.data["legacy_entity_ids"])
        entry.version = 2
        self.assertFalse(await integration.async_migrate_entry(hass, entry))


class IsolationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entries = [Entry("home", 999001, 10006, legacy=True), Entry("office", 999002, 10007)]
        self.hass = make_hass(self.entries)
        self.servers = [make_server(self.hass, entry) for entry in self.entries]

    async def test_startup_zone_names_update_only_the_reporting_panels_bypass_switches(self):
        switch_platform = entities.switch_module
        bypasses = []
        for server, entry in zip(self.servers, self.entries):
            server.zones.clear()
            server.installed_zones = 0
            entry.runtime_data = server
            added = []
            await switch_platform.async_setup_entry(self.hass, entry, added.extend)
            server._fire_event("pima_zones_initialized", {"count": 1})
            await self.hass.bus.flush()
            bypass = next(
                entity for entity in added
                if isinstance(entity, switch_platform.PimaZoneBypassSwitch)
            )
            bypass.hass = self.hass
            bypasses.append(bypass)

        home, office = bypasses
        self.assertEqual(home._attr_name, "Zone 1 bypass")
        self.assertEqual(office._attr_name, "Zone 1 bypass")

        self.servers[0].process_data({
            "frame_type": "DATA", "id": 260, "start_order": 1,
            "parameters": ["Home door"], "more": "no",
        })
        await self.hass.bus.flush()
        self.assertEqual(home._attr_name, "Home door bypass")
        self.assertEqual(office._attr_name, "Zone 1 bypass")
        self.assertEqual(home.state_write_count, 1)
        self.assertEqual(getattr(office, "state_write_count", 0), 0)
        self.assertFalse(home._attr_available)

        self.servers[1].process_data({
            "frame_type": "DATA", "id": 260, "start_order": 1,
            "parameters": ["Office door"], "more": "no",
        })
        await self.hass.bus.flush()
        self.assertEqual(home._attr_name, "Home door bypass")
        self.assertEqual(office._attr_name, "Office door bypass")
        self.assertEqual(home.state_write_count, 1)
        self.assertEqual(office.state_write_count, 1)

    async def test_every_platform_ignores_other_panels_events_and_untagged_events(self):
        platforms = (
            entities.alarm_module, entities.binary_module, entities.sensor_module,
            entities.switch_module, entities.siren_module, entities.button_module,
        )
        groups = []
        for server, entry in zip(self.servers, self.entries):
            group = []
            def add(new, group=group):
                for entity in new:
                    entity.hass = self.hass
                    group.append(entity)
            for platform in platforms:
                await platform.async_setup_entry(self.hass, SimpleNamespace(runtime_data=server, async_on_unload=entry.async_on_unload), add)
            groups.append(group)

        events = [
            ("pima_state", {"state": "triggered", "partition": 1, "zone": 1}),
            ("pima_zone_update", {"zone": 1, "open": True, "name": "Office door", "manual_bypassed": True}),
            ("pima_siren_update", {"siren": 1, "is_on": True}),
            ("pima_output_update", {"output": 1, "is_on": True}),
            ("pima_faults_updated", {"problem": True, "fault_count": 1, "active_faults": ["AC Loss"]}),
            ("pima_last_seen", {"last_seen": "2026-11-01T10:00:00+00:00"}),
            ("pima_zones_initialized", {"count": 2}),
            ("pima_partitions_updated", {"partitions": [1, 2]}),
            ("pima_disconnected", {}),
        ]
        initial_count = len(groups[0])
        for name, data in events:
            self.servers[1]._fire_event(name, data)
        await self.hass.bus.flush()
        self.assertEqual(len(groups[0]), initial_count)
        self.assertTrue(all(getattr(entity, "state_write_count", 0) == 0 for entity in groups[0]))
        self.assertGreater(len(groups[1]), initial_count)
        office_alarm = next(entity for entity in groups[1] if isinstance(entity, entities.alarm_module.PimaAlarmControlPanel) and entity.partition == 1)
        self.assertEqual(office_alarm._attr_alarm_state, "triggered")
        self.assertFalse(office_alarm._attr_available)
        writes = [getattr(entity, "state_write_count", 0) for entity in groups[1]]
        for name, data in events:
            self.hass.bus.async_fire(name, data)
        await self.hass.bus.flush()
        self.assertEqual(writes, [getattr(entity, "state_write_count", 0) for entity in groups[1]])
        self.assertEqual(len(groups[0]), initial_count)

        # Subscription cleanup of one entry must leave the other subscribed.
        for callback in self.entries[1].unload_callbacks:
            callback()
        self.servers[0]._fire_event("pima_state", {"state": "armed_away", "partition": 1})
        await self.hass.bus.flush()
        home_alarm = next(entity for entity in groups[0] if isinstance(entity, entities.alarm_module.PimaAlarmControlPanel))
        self.assertEqual(home_alarm._attr_alarm_state, "armed_away")
        self.assertEqual(writes, [getattr(entity, "state_write_count", 0) for entity in groups[1]])

    async def test_button_connectivity_subscription_is_scoped_and_removable(self):
        buttons = []
        for server in self.servers:
            button = entities.button_module.PimaArmingButton(server, "arm_home_3", 15)
            button.hass = self.hass
            callbacks = []
            button.async_on_remove = callbacks.append
            await button.async_added_to_hass()
            buttons.append((button, callbacks))
        self.servers[1]._fire_event("pima_disconnected", {})
        await self.hass.bus.flush()
        self.assertTrue(buttons[0][0]._attr_available)
        self.assertFalse(buttons[1][0]._attr_available)
        for callback in buttons[1][1]:
            callback()
        self.servers[1]._fire_event("pima_connected", {})
        await self.hass.bus.flush()
        self.assertFalse(buttons[1][0]._attr_available)

    def test_entity_and_device_ids_are_distinct_including_overlapping_partitions(self):
        def all_entities(server):
            return [
                entities.alarm_module.PimaAlarmControlPanel(server, 1),
                entities.alarm_module.PimaAlarmControlPanel(server, 2),
                entities.binary_module.PimaZoneBinarySensor(server, 1),
                entities.binary_module.PimaPanelTroubleBinarySensor(server),
                entities.binary_module.PimaPanelConnectivityBinarySensor(server),
                entities.sensor_module.PimaDiagnosticSensor(server, "last_seen", None),
                entities.switch_module.PimaOutputSwitch(server, 1),
                entities.switch_module.PimaZoneBypassSwitch(server, 1),
                entities.siren_module.PimaSiren(server, 1),
                entities.button_module.PimaArmingButton(server, "arm_home_3", 15, 2),
            ]
        home, office = map(all_entities, self.servers)
        self.assertFalse({entity._attr_unique_id for entity in home} & {entity._attr_unique_id for entity in office})
        self.assertEqual(home[0]._attr_unique_id, "pima_alarm")
        self.assertEqual(office[0]._attr_unique_id, "pima_999002_alarm")
        for first, second in zip(home, office):
            self.assertNotEqual(first._attr_device_info["identifiers"], second._attr_device_info["identifiers"])
        self.servers[0].legacy_entity_ids = False
        self.assertNotEqual(panel_unique_id(self.servers[0], "pima_zone_1"), panel_unique_id(self.servers[1], "pima_zone_1"))

    async def test_all_custom_actions_route_to_selected_panel(self):
        await integration.async_setup(self.hass, {})
        for server, entry in zip(self.servers, self.entries):
            server.send_operation = AsyncMock()
            server.send_zone_bypass = AsyncMock()
            server.async_refresh_faults = AsyncMock()
            self.hass.data["pima"][entry.entry_id] = server
        for action, operation in ARMING_SERVICES.items():
            await self.hass.services.call(action, config_entry_id="office", partition=2)
            self.servers[1].send_operation.assert_awaited_with(operation, partition=2)
        await self.hass.services.call("bypass_zone", config_entry_id="office", zone=1)
        self.servers[1].send_zone_bypass.assert_awaited_with(1, True)
        await self.hass.services.call("unbypass_zone", config_entry_id="office", zone=1)
        self.servers[1].send_zone_bypass.assert_awaited_with(1, False)
        await self.hass.services.call("refresh_faults", config_entry_id="office")
        self.servers[1].async_refresh_faults.assert_awaited_once()
        self.servers[0].send_operation.assert_not_awaited()
        self.servers[0].send_zone_bypass.assert_not_awaited()
        self.servers[0].async_refresh_faults.assert_not_awaited()

    async def test_ambiguous_actions_fail_even_if_only_one_panel_is_loaded(self):
        await integration.async_setup(self.hass, {})
        self.hass.data["pima"]["home"] = self.servers[0]
        for action, kwargs in (("arm_home_1", {}), ("bypass_zone", {"zone": 1}), ("refresh_faults", {})):
            with self.assertRaisesRegex(ServiceValidationError, "Select a PIMA panel"):
                await self.hass.services.call(action, **kwargs)
        with self.assertRaisesRegex(ServiceValidationError, "unavailable"):
            await self.hass.services.call("refresh_faults", config_entry_id="office")
        with self.assertRaisesRegex(ServiceValidationError, "not a PIMA"):
            await self.hass.services.call("refresh_faults", config_entry_id="unrelated")

    async def test_single_panel_untargeted_actions_stay_compatible(self):
        self.entries.pop()
        await integration.async_setup(self.hass, {})
        server = self.servers[0]
        server.send_operation = AsyncMock()
        self.hass.data["pima"]["home"] = server
        await self.hass.services.call("arm_home_1")
        server.send_operation.assert_awaited_once_with(13, partition=1)
        server.connected = False
        with self.assertRaisesRegex(ServiceValidationError, "unavailable"):
            await self.hass.services.call("arm_home_1")

    async def test_standard_entity_controls_use_only_their_own_server(self):
        home, office = self.servers
        for server in self.servers:
            server.send_operation = AsyncMock()
            server.send_zone_bypass = AsyncMock()
        alarm = entities.alarm_module.PimaAlarmControlPanel(office, 1)
        await alarm.async_alarm_arm_away()
        office.send_operation.assert_awaited_with(12, partition=1)
        await alarm.async_alarm_disarm()
        office.send_operation.assert_awaited_with(17, partition=1)
        await entities.button_module.PimaArmingButton(office, "arm_home_3", 15, 2).async_press()
        office.send_operation.assert_awaited_with(15, partition=2)
        await entities.siren_module.PimaSiren(office, 1).async_turn_off()
        office.send_operation.assert_awaited_with(36, partition=0, order=1)
        await entities.switch_module.PimaOutputSwitch(office, 1).async_turn_on()
        office.send_operation.assert_awaited_with(35, partition=0, order=34)
        await entities.switch_module.PimaZoneBypassSwitch(office, 1).async_turn_on()
        office.send_zone_bypass.assert_awaited_with(1, True)
        home.send_operation.assert_not_awaited()
        home.send_zone_bypass.assert_not_awaited()

    async def test_action_schemas_reject_invalid_partition_and_zone(self):
        await integration.async_setup(self.hass, {})
        for action, kwargs in (
            ("arm_home_1", {"partition": 0}),
            ("arm_home_1", {"partition": 17}),
            ("bypass_zone", {"zone": 0}),
            ("unbypass_zone", {"zone": 145}),
            ("bypass_zone", {}),
        ):
            with self.assertRaises(vol.Invalid):
                await self.hass.services.call(action, config_entry_id="office", **kwargs)

    async def test_setup_failure_and_unload_do_not_remove_other_panel_or_actions(self):
        await integration.async_setup(self.hass, {})
        for server in self.servers:
            server.start = AsyncMock()
            server.stop = AsyncMock()
        with patch.object(integration, "PimaServer", side_effect=self.servers):
            await integration.async_setup_entry(self.hass, self.entries[0])
            self.hass.config_entries.async_forward_entry_setups.side_effect = RuntimeError("platform failure")
            with self.assertRaisesRegex(RuntimeError, "platform failure"):
                await integration.async_setup_entry(self.hass, self.entries[1])
        self.assertEqual(list(self.hass.data["pima"]), ["home"])
        self.servers[1].stop.assert_awaited_once()
        self.servers[0].stop.assert_not_awaited()
        self.assertIn("refresh_faults", self.hass.services.handlers)
        self.hass.config_entries.async_unload_platforms.return_value = False
        self.assertFalse(await integration.async_unload_entry(self.hass, self.entries[0]))
        self.servers[0].stop.assert_not_awaited()
        self.hass.config_entries.async_unload_platforms.return_value = True
        self.assertTrue(await integration.async_unload_entry(self.hass, self.entries[0]))
        self.assertEqual(self.hass.data["pima"], {})
        self.assertIn("refresh_faults", self.hass.services.handlers)

    async def test_unloading_one_panel_leaves_other_panel_actions_working(self):
        await integration.async_setup(self.hass, {})
        for entry, server in zip(self.entries, self.servers):
            entry.runtime_data = server
            server.stop = AsyncMock()
            server.async_refresh_faults = AsyncMock()
            self.hass.data["pima"][entry.entry_id] = server
        await integration.async_unload_entry(self.hass, self.entries[0])
        await self.hass.services.call("refresh_faults", config_entry_id="office")
        self.servers[1].async_refresh_faults.assert_awaited_once()
        self.servers[1].stop.assert_not_awaited()

    async def test_listener_bind_failure_does_not_change_other_panel(self):
        self.hass.data["pima"]["home"] = self.servers[0]
        self.servers[1].start = AsyncMock(side_effect=OSError("port busy"))
        with patch.object(integration, "PimaServer", return_value=self.servers[1]):
            with self.assertRaises(ConfigEntryNotReady):
                await integration.async_setup_entry(self.hass, self.entries[1])
        self.assertEqual(list(self.hass.data["pima"]), ["home"])

    def test_action_selectors_and_translations_cover_panel_and_port_conflicts(self):
        actions = yaml.safe_load((ROOT / "custom_components/pima/services.yaml").read_text())
        for action in (*ARMING_SERVICES, "bypass_zone", "unbypass_zone", "refresh_faults"):
            self.assertEqual(actions[action]["fields"]["config_entry_id"]["selector"], {"config_entry": {"integration": "pima"}})
        for name in ("strings.json", "translations/en.json", "translations/he.json"):
            content = json.loads((ROOT / "custom_components/pima" / name).read_text(encoding="utf-8"))
            self.assertIn("port_in_use", content["config"]["error"])
            self.assertIn("port_in_use", content["config"]["abort"])


class ProtocolIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = make_hass([])
        self.home = make_server(self.hass, Entry("home", 999001, 10006))
        self.office = make_server(self.hass, Entry("office", 999002, 10007))

    async def test_panels_can_report_hebrew_names_in_different_encodings(self):
        from test_server import FakeWriter
        from custom_components.pima.server import JsonFrameBuffer

        for server, encoding in ((self.home, "windows-1255"), (self.office, "utf-8")):
            server.writer = FakeWriter()
            expected_zone = "דלת מחסן"
            expected_user = "משתמש בדיקה"
            for data_id, expected in ((260, expected_zone), (411, expected_user)):
                raw = json.dumps({
                    "frame_type": "DATA", "account": str(server.account),
                    "counter": data_id, "id": data_id, "start_order": 1,
                    "parameters": [expected], "more": "no",
                }, ensure_ascii=False).encode(encoding)
                message = JsonFrameBuffer().feed(raw)[0]
                await server.handle_message(message)
            self.assertEqual(server.zones[1]["name"], expected_zone)
            self.assertEqual(server.users[1], expected_user)
        self.assertTrue(all(data["config_entry_id"] in {"home", "office"} for _, data in self.hass.bus.events))

    async def test_identical_command_counters_acknowledge_only_their_own_panel(self):
        from test_server import FakeWriter
        for server in (self.home, self.office):
            server.writer = FakeWriter()
            server._account_verified = True
            server._request_partition_status = AsyncMock()
        commands = [asyncio.create_task(server.send_operation(13)) for server in (self.home, self.office)]
        await asyncio.sleep(0)
        self.assertEqual(self.home.writer.frames[0]["counter"], self.office.writer.frames[0]["counter"])
        self.assertEqual(self.home.writer.frames[0]["account"], 999001)
        self.assertEqual(self.office.writer.frames[0]["account"], 999002)
        await self.home.handle_message({"frame_type": "ACK", "counter": 1, "account": 999001})
        await commands[0]
        self.assertFalse(commands[1].done())
        await self.office.handle_message({"frame_type": "ACK", "counter": 1, "account": 999002})
        await commands[1]

    async def test_wrong_account_or_missing_initial_identity_closes_connection_without_commands(self):
        from test_server import FakeWriter
        for message in (
            {"frame_type": "NULL", "account": 999001, "counter": 1},
            {"frame_type": "NULL", "counter": 1},
            {"frame_type": "NULL", "account": "invalid", "counter": 1},
        ):
            self.office.writer = writer = FakeWriter()
            self.office.connected = True
            self.office._account_verified = False
            await self.office.handle_message(message, writer=writer)
            self.assertTrue(writer.closed)
            self.assertEqual(writer.frames, [])
            self.assertFalse(self.office.connected)
            self.assertEqual(self.office.zones[1]["name"], "Door")

    async def test_commands_cannot_send_credentials_before_identity_is_verified(self):
        from test_server import FakeWriter
        self.office.writer = writer = FakeWriter()
        with self.assertRaisesRegex(PimaCommandError, "verification"):
            await self.office.send_operation(13)
        self.assertEqual(writer.frames, [])
        self.assertEqual(self.office._pending_commands, {})

    async def test_real_tcp_connections_reconnect_and_independent_stop(self):
        """Two real local TCP listeners, not mocked connection handlers."""
        clients = []
        servers = (self.home, self.office)
        try:
            for server in servers:
                server.port = 0
                server._send_init_requests = AsyncMock()
                await server.start()
                port = server.server.sockets[0].getsockname()[1]
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                clients.append((reader, writer, port))
                writer.write(json.dumps({"frame_type": "NULL", "counter": 1, "account": str(server.account)}).encode())
                await writer.drain()
                ack = await asyncio.wait_for(reader.read(4096), 2)
                self.assertEqual(json.loads(ack)["account"], server.account)
            self.assertNotEqual(clients[0][2], clients[1][2])
            self.assertTrue(self.home._account_verified)
            self.assertTrue(self.office._account_verified)
            old_office_writer = self.office.writer
            clients[1][1].close()
            await clients[1][1].wait_closed()
            reader, writer = await asyncio.open_connection("127.0.0.1", clients[1][2])
            clients.append((reader, writer, clients[1][2]))
            writer.write(json.dumps({"frame_type": "NULL", "counter": 2, "account": 999002}).encode())
            await writer.drain()
            self.assertEqual(json.loads(await asyncio.wait_for(reader.read(4096), 2))["account"], 999002)
            self.assertIsNot(self.office.writer, old_office_writer)
            await self.home.stop()
            self.assertTrue(self.office.connected)
            self.assertIsNotNone(self.office.writer)
            self.assertEqual(self.office._send_init_requests.await_count, 2)
            self.assertTrue(all(data["config_entry_id"] in {"home", "office"} for _, data in self.hass.bus.events))
        finally:
            for _, writer, _ in clients:
                writer.close()
                await writer.wait_closed()
            for server in servers:
                await server.stop()
            await asyncio.sleep(0)


if __name__ == "__main__":
    unittest.main()
