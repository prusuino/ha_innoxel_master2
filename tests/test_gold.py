"""What the quality scale asks for beyond Bronze: translated errors, the repair
notice, the Reconfigure dialog, deleting devices, parallel updates, icons.

These tests reach the stand-in master in memory; no socket is opened.
"""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import re
from unittest.mock import AsyncMock

from homeassistant.config_entries import ConfigEntryState, ConfigSubentryData
from homeassistant.const import CONF_HOST, CONF_PORT, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.innoxel_master2 import DATA_RELEASED, async_remove_config_entry_device
from custom_components.innoxel_master2.client import Master2ProtocolError, decode_weather
from custom_components.innoxel_master2.const import DOMAIN, UNREACHABLE_ISSUE_AFTER, WEATHER_EVERY

from .conftest import MEMORY_HOST, MEMORY_PORT, WEATHER_EXAMPLE, FakeMaster, MemoryClient

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "no_refresh_delay")

COMPONENT = Path(__file__).parent.parent / "custom_components" / DOMAIN
OTHER_HOST = "other-device-server.invalid"


def channel(subentry_type: str, title: str, **data: str) -> ConfigSubentryData:
    return ConfigSubentryData(data=data, subentry_type=subentry_type, title=title, unique_id=None)


def new_entry(hass: HomeAssistant, *channels: ConfigSubentryData, host: str = MEMORY_HOST) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Innoxel Master 2",
        data={CONF_HOST: host, CONF_PORT: MEMORY_PORT},
        subentries_data=list(channels),
    )
    entry.add_to_hass(hass)
    return entry


async def setup(hass: HomeAssistant, *channels: ConfigSubentryData) -> MockConfigEntry:
    entry = new_entry(hass, *channels)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def channel_entity(hass: HomeAssistant, entry: MockConfigEntry, title: str) -> str:
    subentry = next(s for s in entry.subentries.values() if s.title == title)
    registry = er.async_get(hass)
    return next(
        item.entity_id
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
        if item.unique_id == f"{entry.entry_id}_{subentry.subentry_id}"
    )


def connection_switch(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    entity = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_connection")
    assert entity is not None
    return entity


# --- parallel updates, icons, texts ---------------------------------------


@pytest.mark.parametrize(
    "platform", ["binary_sensor", "button", "cover", "light", "sensor", "switch"]
)
def test_every_platform_declares_parallel_updates(platform: str) -> None:
    module = importlib.import_module(f"custom_components.{DOMAIN}.{platform}")
    assert module.PARALLEL_UPDATES == 0


def test_no_icon_or_fixed_name_is_set_in_code() -> None:
    icons = json.loads((COMPONENT / "icons.json").read_text(encoding="utf-8"))
    assert icons["services"]["send_key"]["service"].startswith("mdi:")
    for source in COMPONENT.glob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert "_attr_icon" not in text and "def icon" not in text, source.name
        # The only name set in code is "none": a channel takes its device name.
        assert re.findall(r"_attr_name\s*=\s*(.+)", text) in ([], ["None"]), source.name


def test_every_translation_key_in_the_code_has_a_text() -> None:
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    entity_keys = {key for platform in strings["entity"].values() for key in platform}
    known = set(strings["exceptions"]) | set(strings["issues"]) | entity_keys
    used: set[str] = set()
    for source in COMPONENT.glob("*.py"):
        used |= set(re.findall(r'translation_key="([a-z_]+)"', source.read_text(encoding="utf-8")))
    assert used and used <= known, used - known
    for key in ("cannot_connect", "update_failed", "command_failed"):
        assert "{error}" in strings["exceptions"][key]["message"]
    assert "{name}" in strings["issues"]["unreachable"]["description"]


# --- translated errors ----------------------------------------------------


async def test_setup_is_retried_with_a_translated_reason_when_nothing_answers(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.down = True
    entry = new_entry(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.reason == "Cannot connect: nothing answers"
    assert entry.error_reason_translation_key == "cannot_connect"
    assert entry.error_reason_translation_placeholders == {"error": "Cannot connect: nothing answers"}
    assert memory_master.clients[0].closed == 1


async def test_setup_is_retried_when_the_first_state_read_fails(
    hass: HomeAssistant, memory_master: FakeMaster, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        MemoryClient, "get_states", AsyncMock(side_effect=Master2ProtocolError("State string has length 3"))
    )
    entry = new_entry(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert memory_master.commands == ["V"]
    assert memory_master.clients[0].closed == 1


async def test_a_failed_poll_carries_its_translation_and_the_plain_text(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.wiring[(10, 1)] = [(0, 3)]
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    lamp = channel_entity(hass, entry, "Test lamp")
    coordinator = entry.runtime_data

    memory_master.down = True
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    error = coordinator.last_exception
    assert str(error) == "Cannot connect: nothing answers"
    assert error.translation_domain == DOMAIN
    assert error.translation_key == "update_failed"
    assert error.translation_placeholders == {"error": "Cannot connect: nothing answers"}
    assert hass.states.get(lamp).state == STATE_UNAVAILABLE

    memory_master.down = False
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(lamp).state == STATE_OFF


async def test_a_rejected_key_is_a_translated_error(hass: HomeAssistant, memory_master: FakeMaster) -> None:
    entry = await setup(hass, channel("button", "Scene", key="I11-3"))
    button = channel_entity(hass, entry, "Scene")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert memory_master.keys == [(11, 3, 2)]

    memory_master.reject_keys = "F06"
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert raised.value.translation_domain == DOMAIN
    assert raised.value.translation_key == "command_failed"
    assert raised.value.translation_placeholders == {"error": "Master returned F06"}


# --- repair notice --------------------------------------------------------


async def test_a_master_that_stays_silent_gets_a_repair_notice_until_it_answers(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    issues = ir.async_get(hass)
    issue_id = f"unreachable_{entry.entry_id}"

    memory_master.down = True
    for poll in range(1, UNREACHABLE_ISSUE_AFTER + 3):
        await coordinator.async_refresh()
        issue = issues.async_get_issue(DOMAIN, issue_id)
        assert (issue is not None) is (poll >= UNREACHABLE_ISSUE_AFTER), f"after poll {poll}"
    assert issue.translation_key == "unreachable"
    assert issue.translation_placeholders == {"name": "Innoxel Master 2"}
    assert issue.severity is ir.IssueSeverity.WARNING
    assert not issue.is_fixable

    memory_master.down = False
    await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, issue_id) is None

    # A short interruption is not worth a notice.
    memory_master.down = True
    for _ in range(UNREACHABLE_ISSUE_AFTER - 1):
        await coordinator.async_refresh()
    memory_master.down = False
    await coordinator.async_refresh()
    memory_master.down = True
    await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_the_repair_notice_goes_with_the_entry_and_with_the_connection_switch(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    coordinator = entry.runtime_data
    issues = ir.async_get(hass)
    issue_id = f"unreachable_{entry.entry_id}"
    connection = next(
        item.entity_id
        for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if item.unique_id.endswith("_connection")
    )

    memory_master.down = True
    for _ in range(UNREACHABLE_ISSUE_AFTER):
        await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, issue_id) is not None

    # Switched off on purpose: no notice, however often something reads.
    await hass.services.async_call("switch", "turn_off", {"entity_id": connection}, blocking=True)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    assert coordinator.last_exception.translation_key == "connection_off"
    assert str(coordinator.last_exception) == "The connection is switched off"
    for _ in range(UNREACHABLE_ISSUE_AFTER + 1):
        await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, issue_id) is None

    await hass.services.async_call("switch", "turn_on", {"entity_id": connection}, blocking=True)
    assert hass.states.get(connection).state == STATE_ON
    for _ in range(UNREACHABLE_ISSUE_AFTER):
        await coordinator.async_refresh()
    assert issues.async_get_issue(DOMAIN, issue_id) is not None
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None


# --- Reconfigure ----------------------------------------------------------


async def test_reconfigure_changes_the_address_and_keeps_the_channels(
    hass: HomeAssistant, memory_master: FakeMaster, caplog: pytest.LogCaptureFixture
) -> None:
    memory_master.wiring[(10, 1)] = [(0, 3)]
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    lamp = channel_entity(hass, entry, "Test lamp")
    subentries = dict(entry.subentries)

    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reconfigure"

    # Nothing answers at the new address: the form comes back, nothing changes.
    memory_master.down = True
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: OTHER_HOST, CONF_PORT: 4002}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert entry.data == {CONF_HOST: MEMORY_HOST, CONF_PORT: MEMORY_PORT}

    memory_master.down = False
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: OTHER_HOST, CONF_PORT: 4002}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: OTHER_HOST, CONF_PORT: 4002}
    assert entry.state is ConfigEntryState.LOADED
    assert (entry.runtime_data.client.host, entry.runtime_data.client.port) == (OTHER_HOST, 4002)
    assert dict(entry.subentries) == subentries
    assert channel_entity(hass, entry, "Test lamp") == lamp
    assert hass.states.get(lamp).state == STATE_OFF
    assert "update listener" not in caplog.text


async def test_reconfigure_with_the_same_address_opens_no_second_connection(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    clients = len(memory_master.clients)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: MEMORY_HOST, CONF_PORT: MEMORY_PORT}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert len(memory_master.clients) == clients


async def test_reconfigure_refuses_the_address_of_another_master(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    other = new_entry(hass, host=OTHER_HOST)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: OTHER_HOST, CONF_PORT: MEMORY_PORT}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == MEMORY_HOST
    assert other.data[CONF_HOST] == OTHER_HOST


# --- devices ----------------------------------------------------------------


async def test_only_a_device_nothing_provides_any_more_can_be_deleted(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(registry, entry.entry_id)
    assert len(devices) == 2  # the master and the channel
    for device in devices:
        assert not await async_remove_config_entry_device(hass, entry, device)

    left_over = registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, f"{entry.entry_id}_gone")}
    )
    assert await async_remove_config_entry_device(hass, entry, left_over)


# --- blinds and the weather station ---------------------------------------


async def test_a_blind_without_motor_outputs_stops_in_its_last_direction(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass, channel("cover", "Blind", key_up="I12-1", key_down="I12-2"))
    cover = channel_entity(hass, entry, "Blind")

    # Nothing was started from here: stop must not press a key.
    await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys == []

    await hass.services.async_call("cover", "open_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys == [(12, 1, 2)]
    await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys == [(12, 1, 2), (12, 1, 2)]
    await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
    assert len(memory_master.keys) == 2

    await hass.services.async_call("cover", "close_cover", {"entity_id": cover}, blocking=True)
    await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys[2:] == [(12, 2, 2), (12, 2, 2)]


async def test_a_blind_that_opens_is_stopped_with_the_up_key(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.wiring[(12, 1)] = [(2, 0)]
    memory_master.wiring[(12, 2)] = [(2, 1)]
    entry = await setup(
        hass,
        channel("cover", "Blind", key_up="I12-1", key_down="I12-2", output_up="O2-0", output_down="O2-1"),
    )
    cover = channel_entity(hass, entry, "Blind")
    await hass.services.async_call("cover", "open_cover", {"entity_id": cover}, blocking=True)
    assert hass.states.get(cover).state == "opening"
    await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys == [(12, 1, 2), (12, 1, 2)]
    assert memory_master.outputs == set()


def two_way_blind(memory_master: FakeMaster) -> ConfigSubentryData:
    """A blind whose motor outputs are known."""
    memory_master.wiring[(12, 1)] = [(2, 0)]
    memory_master.wiring[(12, 2)] = [(2, 1)]
    return channel("cover", "Blind", key_up="I12-1", key_down="I12-2", output_up="O2-0", output_down="O2-1")


async def test_a_blind_that_moves_is_not_stopped_by_the_same_command_again(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass, two_way_blind(memory_master))
    cover = channel_entity(hass, entry, "Blind")
    for service, key, state in (("open_cover", 1, "opening"), ("close_cover", 2, "closing")):
        memory_master.keys.clear()
        memory_master.outputs.clear()
        for _ in range(2):
            await hass.services.async_call("cover", service, {"entity_id": cover}, blocking=True)
        assert memory_master.keys == [(12, key, 2)]
        assert hass.states.get(cover).state == state


async def test_a_blind_is_stopped_before_it_runs_the_other_way(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass, two_way_blind(memory_master))
    cover = channel_entity(hass, entry, "Blind")
    await hass.services.async_call("cover", "close_cover", {"entity_id": cover}, blocking=True)
    memory_master.lag = 2  # the motor output takes a few polls to go off
    await hass.services.async_call("cover", "open_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys == [(12, 2, 2), (12, 2, 2), (12, 1, 2)]
    memory_master._answer("y")
    memory_master._answer("y")
    assert memory_master.outputs == {(2, 0)}


async def test_a_blind_that_does_not_stop_gets_no_further_impulse(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass, two_way_blind(memory_master))
    cover = channel_entity(hass, entry, "Blind")
    memory_master.outputs = {(2, 1)}
    memory_master.wiring.clear()
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call("cover", "open_cover", {"entity_id": cover}, blocking=True)
    assert raised.value.translation_key == "blind_still_moving"
    assert memory_master.keys == [(12, 2, 2)]


async def test_a_stop_long_after_the_command_starts_nothing(
    hass: HomeAssistant, memory_master: FakeMaster, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without motor outputs: the blind arrived long ago, an impulse would start it."""
    entry = await setup(hass, channel("cover", "Blind", key_up="I12-1", key_down="I12-2"))
    cover = channel_entity(hass, entry, "Blind")
    await hass.services.async_call("cover", "open_cover", {"entity_id": cover}, blocking=True)
    monkeypatch.setattr("custom_components.innoxel_master2.cover.MOVE_TIMEOUT", -1)
    await hass.services.async_call("cover", "stop_cover", {"entity_id": cover}, blocking=True)
    assert memory_master.keys == [(12, 1, 2)]


async def test_no_key_is_pressed_when_the_state_cannot_be_read(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.outputs = {(0, 3), (2, 0)}
    memory_master.dimmers[(0, 2)] = 120
    blind = two_way_blind(memory_master)
    entry = await setup(
        hass,
        channel("switch", "Lamp", key="I10-1", output="O0-3"),
        channel("dimmer", "Table", key="I10-3", dimmer="D0-2"),
        blind,
    )
    memory_master.mute = {"y"}  # only the state read fails, a key would get through
    for domain, service, title in (
        ("switch", "turn_off", "Lamp"),
        ("light", "turn_off", "Table"),
        ("cover", "stop_cover", "Blind"),
        ("cover", "close_cover", "Blind"),
    ):
        entity = channel_entity(hass, entry, title)
        with pytest.raises(HomeAssistantError) as raised:
            await hass.services.async_call(domain, service, {"entity_id": entity}, blocking=True)
        assert raised.value.translation_key == "update_failed"
        memory_master.mute = set()
        await entry.runtime_data.async_refresh()  # available again
        memory_master.mute = {"y"}
    assert memory_master.keys == []


async def test_a_key_whose_answer_is_lost_is_judged_by_its_effect(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.wiring[(10, 1)] = [(0, 3)]
    entry = await setup(hass, channel("switch", "Lamp", key="I10-1", output="O0-3"))
    lamp = channel_entity(hass, entry, "Lamp")
    memory_master.mute = {"Y"}
    await hass.services.async_call("switch", "turn_on", {"entity_id": lamp}, blocking=True)
    assert memory_master.keys == [(10, 1, 2)]
    assert hass.states.get(lamp).state == STATE_ON
    # the output did not follow: the command failed
    memory_master.wiring.clear()
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call("switch", "turn_off", {"entity_id": lamp}, blocking=True)
    assert raised.value.translation_key == "command_failed"
    assert memory_master.keys == [(10, 1, 2)] * 2


async def test_weather_entities_appear_when_a_station_answers_later(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    registry = er.async_get(hass)

    def weather_entities() -> list[er.RegistryEntry]:
        return [
            item
            for item in er.async_entries_for_config_entry(registry, entry.entry_id)
            if item.domain in ("sensor", "binary_sensor")
        ]

    assert weather_entities() == []

    memory_master.weather = WEATHER_EXAMPLE
    coordinator = entry.runtime_data
    coordinator._poll_count = 0  # the next poll reads the weather station
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert len(weather_entities()) == 7
    # A later poll must not add them a second time.
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert len(weather_entities()) == 7

    # The station stops delivering valid data: the values become unavailable.
    memory_master.weather = "0" * 24
    coordinator._poll_count = 0
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert {hass.states.get(item.entity_id).state for item in weather_entities()} == {STATE_UNAVAILABLE}

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_unload_without_a_weather_station_leaves_nothing_behind(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert memory_master.clients[0].closed == 1


# --- the weather command must not take the channels down ------------------


@pytest.mark.parametrize(
    "weather",
    ["F05", "1234", "Z" * 24],
    ids=["return code", "wrong length", "not hexadecimal"],
)
async def test_the_entry_loads_while_the_weather_command_fails(
    hass: HomeAssistant, memory_master: FakeMaster, weather: str
) -> None:
    memory_master.weather = weather
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(channel_entity(hass, entry, "Test lamp")).state == STATE_OFF


async def test_the_entry_loads_when_the_weather_command_gets_no_answer(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.mute = {"s"}
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(channel_entity(hass, entry, "Test lamp")).state == STATE_OFF


async def test_a_failing_weather_read_keeps_the_last_value_and_is_not_repeated_every_poll(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.weather = WEATHER_EXAMPLE
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    coordinator = entry.runtime_data
    lamp = channel_entity(hass, entry, "Test lamp")
    assert coordinator.data.weather.temperature == 21.1

    memory_master.weather = "F05"
    for _ in range(WEATHER_EVERY + 5):
        await coordinator.async_refresh()
        assert coordinator.last_update_success
    await hass.async_block_till_done()
    # Read once at setup and once when it was due again - not on every poll.
    assert memory_master.commands.count("s") == 2
    assert coordinator.data.weather.temperature == 21.1
    assert hass.states.get(lamp).state == STATE_OFF

    memory_master.weather = WEATHER_EXAMPLE.replace("0B7E", "0B88")
    for _ in range(WEATHER_EVERY):
        await coordinator.async_refresh()
    assert coordinator.data.weather.temperature == 22.1


def test_a_weather_answer_that_is_not_hexadecimal_is_a_protocol_error() -> None:
    with pytest.raises(Master2ProtocolError):
        decode_weather("Z" * 24)
    with pytest.raises(Master2ProtocolError):
        decode_weather(WEATHER_EXAMPLE[:-1] + "G")


# --- the connection switch survives a reload ------------------------------


async def test_a_released_connection_stays_released_over_a_reload(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    memory_master.weather = WEATHER_EXAMPLE
    entry = await setup(hass, channel("switch", "Test lamp", key="I10-1", output="O0-3"))
    connection = connection_switch(hass, entry)
    lamp = channel_entity(hass, entry, "Test lamp")
    await hass.services.async_call("switch", "turn_off", {"entity_id": connection}, blocking=True)
    await hass.async_block_till_done()
    sent = list(memory_master.commands)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    client = entry.runtime_data.client
    assert client is memory_master.clients[-1] and len(memory_master.clients) == 2
    assert client.paused
    # Nothing was sent: the connection still belongs to INNOXEL Setup.
    assert memory_master.commands == sent
    assert hass.states.get(connection).state == STATE_OFF
    assert hass.states.get(lamp).state == STATE_UNAVAILABLE
    assert entry.runtime_data.revision == "09.23"
    assert entry.runtime_data.update_interval is None

    await hass.services.async_call("switch", "turn_on", {"entity_id": connection}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(connection).state == STATE_ON
    assert hass.states.get(lamp).state == STATE_OFF
    assert entry.runtime_data.update_interval is not None

    # Switched on again: the next reload takes the connection as usual.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert not entry.runtime_data.client.paused
    assert hass.states.get(connection).state == STATE_ON
    assert hass.states.get(lamp).state == STATE_OFF


async def test_a_released_connection_is_forgotten_when_the_entry_is_removed(
    hass: HomeAssistant, memory_master: FakeMaster
) -> None:
    entry = await setup(hass)
    connection = connection_switch(hass, entry)
    await hass.services.async_call("switch", "turn_off", {"entity_id": connection}, blocking=True)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.data.get(DATA_RELEASED)
