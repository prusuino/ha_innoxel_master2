"""Data update coordinator of the Innoxel Master 2 integration."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import (
    KEY_IMPULSE,
    Address,
    Master2Client,
    Master2CommandError,
    Master2Error,
    States,
    Weather,
)
from .const import (
    DOMAIN,
    REFRESH_STEP,
    REFRESH_TRIES,
    SCAN_INTERVAL,
    UNREACHABLE_ISSUE_AFTER,
    WEATHER_EVERY,
)

_LOGGER = logging.getLogger(__name__)

type Master2ConfigEntry = ConfigEntry[Master2Coordinator]


@dataclass(frozen=True)
class Master2Data:
    """One poll result."""

    states: States
    weather: Weather | None


class Master2Coordinator(DataUpdateCoordinator[Master2Data]):
    """Polls output/dimmer states and, less often, the weather station."""

    config_entry: Master2ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: Master2ConfigEntry,
        client: Master2Client,
        revision: str,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL),
        )
        self.client = client
        self.revision = revision
        # Commands that read a state, decide and press a key run one at a
        # time: the keys toggle, so two overlapping commands (quick taps in
        # the UI, two automations) would both see the old state and both
        # press. Polls keep running in between.
        self.command_lock = asyncio.Lock()
        # Registry id of the master device, the parent of the channel devices;
        # set in async_setup_entry when the device is registered.
        self.master_device_id: str | None = None
        self._poll_count = 0
        self._weather: Weather | None = None
        # Whether the last weather read failed, to log it once.
        self._weather_failed = False
        # Polls that failed in a row, for the repair notice.
        self._failed_polls = 0
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Innoxel",
            model="Master 2",
            sw_version=revision,
        )

    async def _async_update_data(self) -> Master2Data:
        try:
            states = await self.client.get_states()
        except Master2Error as err:
            # A read while the connection is switched off does not count.
            if not self.client.paused:
                self._failed_polls += 1
                if self._failed_polls == UNREACHABLE_ISSUE_AFTER:
                    self._async_report_unreachable()
            raise UpdateFailed(
                str(err),
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self.async_clear_unreachable()
        if self._poll_count % WEATHER_EVERY == 0:
            await self._async_read_weather()
        self._poll_count += 1
        return Master2Data(states, self._weather)

    async def _async_read_weather(self) -> None:
        """Read the weather station; a failure never takes the channels down.

        The states were just read, so the master is there. When only the
        weather command fails (a return code, a damaged answer, no answer) the
        last value stays and the command is tried again when it is next due,
        not on every poll.
        """
        try:
            self._weather = await self.client.get_weather()
        except Master2Error as err:
            if not self._weather_failed and not self.client.paused:
                _LOGGER.warning("The weather data cannot be read: %s", err)
                self._weather_failed = True
            return
        if self._weather_failed:
            _LOGGER.info("The weather data can be read again")
            self._weather_failed = False

    @property
    def _unreachable_issue_id(self) -> str:
        return f"unreachable_{self.config_entry.entry_id}"

    @callback
    def _async_report_unreachable(self) -> None:
        """Tell the user under Settings → Repairs that the master is silent."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._unreachable_issue_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="unreachable",
            translation_placeholders={"name": self.config_entry.title},
        )

    @callback
    def async_clear_unreachable(self) -> None:
        """Forget the failed polls and withdraw the repair notice."""
        if self._failed_polls >= UNREACHABLE_ISSUE_AFTER:
            ir.async_delete_issue(self.hass, DOMAIN, self._unreachable_issue_id)
        self._failed_polls = 0

    @property
    def connected(self) -> bool:
        """Return whether the integration uses the connection to the master."""
        return not self.client.paused

    @callback
    def async_start_released(self, data: Master2Data) -> None:
        """Start with the connection switched off, as it was before a reload.

        Nothing is read: the connection belongs to another program. The last
        poll result only tells which entities exist; they are unavailable.
        """
        self._weather = data.weather
        self.data = data
        self.update_interval = None
        self.async_set_update_error(self._connection_off())

    @staticmethod
    def _connection_off() -> UpdateFailed:
        return UpdateFailed(
            "The connection is switched off",
            translation_domain=DOMAIN,
            translation_key="connection_off",
        )

    async def async_set_connected(self, connected: bool) -> None:
        """Release the connection (e.g. for INNOXEL Setup) or take it again."""
        if connected:
            self.client.resume()
            self.update_interval = timedelta(seconds=SCAN_INTERVAL)
            await self.async_refresh()
            return
        self.update_interval = None
        await self.client.pause()
        # Switched off on purpose: that is not a master that does not answer.
        self.async_clear_unreachable()
        # Mark the data as stale so that all channels become unavailable.
        self.async_set_update_error(self._connection_off())

    async def async_send_key(
        self,
        address: Address,
        action: int = KEY_IMPULSE,
        done: Callable[[], bool] | None = None,
    ) -> None:
        """Simulate a key and read the states back at once.

        `done` tells whether the effect the caller expects has arrived (e.g.
        the output is on). While it has not, the states are read again a few
        times; without it they are read once.
        """
        try:
            await self.client.send_key(address, action)
        except Master2CommandError:
            raise
        except Master2Error:
            # The answer is missing, but the master may have carried out the
            # key. It is not sent again; the states tell what happened.
            await self.async_refresh()
            if done is not None and self.last_update_success and done():
                return
            raise
        await self.async_refresh()
        if done is None:
            return
        for _ in range(REFRESH_TRIES):
            if not self.last_update_success or done():
                return
            await asyncio.sleep(REFRESH_STEP)
            await self.async_refresh()
