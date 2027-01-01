"""Innoxel Master 2 integration (serial protocol through a serial device server)."""
from __future__ import annotations

try:  # Home Assistant 2026.10 and newer validate with probatio
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]


from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from .client import (
    KEY_IMPULSE,
    KEY_PRESS,
    KEY_RELEASE,
    Master2Client,
    Master2Error,
    parse_address,
)
from .const import (
    ATTR_ACTION,
    ATTR_ADDRESS,
    ATTR_CONFIG_ENTRY_ID,
    DOMAIN,
    SERVICE_SEND_KEY,
)
from .coordinator import Master2ConfigEntry, Master2Coordinator, Master2Data

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.COVER,
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Entries whose connection is switched off ("Connection to the master"), with
# the firmware revision and the last poll result. Kept in memory only: a
# reload (a channel was added or changed, Reconfigure) must not take the
# connection back while INNOXEL Setup is using it, but after a restart of
# Home Assistant the switch is on again.
DATA_RELEASED: HassKey[dict[str, tuple[str, Master2Data]]] = HassKey(f"{DOMAIN}_released")

KEY_ACTIONS = {"impulse": KEY_IMPULSE, "press": KEY_PRESS, "release": KEY_RELEASE}

SEND_KEY_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_ADDRESS): cv.string,
        vol.Optional(ATTR_ACTION, default="impulse"): vol.In(KEY_ACTIONS),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration services."""

    async def send_key(call: ServiceCall) -> None:
        entries: list[Master2ConfigEntry] = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ]
        entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
        if entry_id:
            entries = [entry for entry in entries if entry.entry_id == entry_id]
        if len(entries) != 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_unique"
            )
        try:
            address = parse_address(call.data[ATTR_ADDRESS], "I")
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_input_address",
                translation_placeholders={"address": call.data[ATTR_ADDRESS]},
            ) from err
        try:
            await entries[0].runtime_data.async_send_key(
                address, KEY_ACTIONS[call.data[ATTR_ACTION]]
            )
        except Master2Error as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    hass.services.async_register(DOMAIN, SERVICE_SEND_KEY, send_key, SEND_KEY_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: Master2ConfigEntry) -> bool:
    """Set up one Master 2."""
    client = Master2Client(entry.data[CONF_HOST], entry.data[CONF_PORT])
    released = hass.data.get(DATA_RELEASED, {}).get(entry.entry_id)
    if released is not None:
        # The connection was switched off before this reload: stay off.
        revision, data = released
        client.paused = True
        coordinator = Master2Coordinator(hass, entry, client, revision)
        coordinator.async_start_released(data)
    else:
        try:
            revision = await client.get_revision()
        except Master2Error as err:
            await client.close()
            raise ConfigEntryNotReady(
                str(err),
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err

        coordinator = Master2Coordinator(hass, entry, client, revision)
        try:
            await coordinator.async_config_entry_first_refresh()
        except ConfigEntryNotReady:
            await client.close()
            raise
    entry.runtime_data = coordinator

    # The master itself: parent of the channel devices, carries the weather.
    master = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **coordinator.device_info
    )
    coordinator.master_device_id = master.id

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: Master2ConfigEntry) -> None:
    """Reload after a channel was added, changed or removed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: Master2ConfigEntry) -> bool:
    """Unload a config entry and release the connection to the device server."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coordinator = entry.runtime_data
        coordinator.async_clear_unreachable()
        released = hass.data.setdefault(DATA_RELEASED, {})
        if coordinator.client.paused and coordinator.data is not None:
            released[entry.entry_id] = (coordinator.revision, coordinator.data)
        else:
            released.pop(entry.entry_id, None)
        await coordinator.client.close()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: Master2ConfigEntry) -> None:
    """Forget a switched-off connection together with the entry."""
    hass.data.get(DATA_RELEASED, {}).pop(entry.entry_id, None)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: Master2ConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow deleting a device in the UI only when nothing provides it any more.

    The devices are the master itself and one per channel (subentry); both are
    part of the config entry, so the list is always complete. A device whose
    channel still exists, or the master, is refused.
    """
    provided = {(DOMAIN, entry.entry_id)} | {
        (DOMAIN, f"{entry.entry_id}_{subentry_id}") for subentry_id in entry.subentries
    }
    return not any(identifier in provided for identifier in device.identifiers)
