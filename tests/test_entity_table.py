"""Entity ids, unique ids and friendly names of every kind of entity, in every
language of the integration.

The table below was taken from version 1.2.1 and must never change: an
existing installation keeps its entities, their history and its automations.
Each row is `entity_id | unique_id | friendly name | device name | enabled`.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.innoxel_master2.const import DOMAIN

from .conftest import MEMORY_HOST, MEMORY_PORT, WEATHER_EXAMPLE, FakeMaster

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "no_refresh_delay")

CHANNELS = (
    ("switch", "sw", "Test lamp", {"key": "I10-1", "output": "O0-3"}),
    ("light", "li", "Küche Licht", {"key": "I10-2", "output": "O0-4"}),
    ("dimmer", "di", "Table", {"key": "I10-3", "dimmer": "D0-2"}),
    ("cover", "co", "Blind South", {"key_up": "I12-1", "key_down": "I12-2"}),
    ("button", "bu", "Scene Evening", {"key": "I11-3"}),
    ("sensor", "se", "Door contact", {"output": "O8-2"}),
)

CHANNEL_ROWS = [
    "binary_sensor.door_contact | m2_se | Door contact | Door contact | True",
    "button.scene_evening | m2_bu | Scene Evening | Scene Evening | True",
    "cover.blind_south | m2_co | Blind South | Blind South | True",
    "light.kuche_licht | m2_li | Küche Licht | Küche Licht | True",
    "light.table | m2_di | Table | Table | True",
    "switch.test_lamp | m2_sw | Test lamp | Test lamp | True",
]

# Entities on the master device: (platform, unique id suffix) -> per language
# (object id suffix, name). Home Assistant puts the device name in front.
MASTER_ENTITIES: dict[tuple[str, str], dict[str, tuple[str, str]]] = {
    ("binary_sensor", "rain"): {
        "en": ("rain", "Rain"),
        "de": ("regen", "Regen"),
        "fr": ("pluie", "Pluie"),
        "it": ("pioggia", "Pioggia"),
    },
    ("sensor", "sun_east"): {
        "en": ("sun_east", "Sun east"),
        "de": ("sonne_ost", "Sonne Ost"),
        "fr": ("soleil_est", "Soleil est"),
        "it": ("sole_est", "Sole est"),
    },
    ("sensor", "sun_south"): {
        "en": ("sun_south", "Sun south"),
        "de": ("sonne_sud", "Sonne Süd"),
        "fr": ("soleil_sud", "Soleil sud"),
        "it": ("sole_sud", "Sole sud"),
    },
    ("sensor", "sun_west"): {
        "en": ("sun_west", "Sun west"),
        "de": ("sonne_west", "Sonne West"),
        "fr": ("soleil_ouest", "Soleil ouest"),
        "it": ("sole_ovest", "Sole ovest"),
    },
    ("sensor", "temperature"): {
        "en": ("temperature", "Temperature"),
        "de": ("temperatur", "Temperatur"),
        "fr": ("temperature", "Température"),
        "it": ("temperatura", "Temperatura"),
    },
    ("sensor", "twilight"): {
        "en": ("twilight", "Twilight"),
        "de": ("dammerung", "Dämmerung"),
        "fr": ("crepuscule", "Crépuscule"),
        "it": ("crepuscolo", "Crepuscolo"),
    },
    ("sensor", "wind_speed"): {
        "en": ("wind_speed", "Wind speed"),
        "de": ("windgeschwindigkeit", "Windgeschwindigkeit"),
        "fr": ("vitesse_du_vent", "Vitesse du vent"),
        "it": ("velocita_del_vento", "Velocità del vento"),
    },
    ("switch", "connection"): {
        "en": ("connection_to_the_master", "Connection to the master"),
        "de": ("verbindung_zum_master", "Verbindung zum Master"),
        "fr": ("connexion_au_master", "Connexion au master"),
        "it": ("connessione_al_master", "Connessione al master"),
    },
}


def expected(language: str) -> list[str]:
    rows = list(CHANNEL_ROWS)
    for (platform, key), names in MASTER_ENTITIES.items():
        object_id, name = names[language]
        rows.append(
            f"{platform}.innoxel_master_2_{object_id} | m2_{key} | "
            f"Innoxel Master 2 {name} | Innoxel Master 2 | True"
        )
    return sorted(rows)


async def entity_table(hass: HomeAssistant, language: str) -> list[str]:
    """Set up a master with every kind of entity and describe what exists."""
    hass.config.language = language
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="m2",
        title="Innoxel Master 2",
        data={CONF_HOST: MEMORY_HOST, CONF_PORT: MEMORY_PORT},
        subentries_data=[
            ConfigSubentryDataWithId(
                data=data, subentry_id=subentry_id, subentry_type=kind, title=title, unique_id=None
            )
            for kind, subentry_id, title, data in CHANNELS
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    devices = dr.async_get(hass)
    rows = []
    for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        state = hass.states.get(item.entity_id)
        device = devices.async_get(item.device_id)
        rows.append(
            " | ".join(
                (
                    item.entity_id,
                    item.unique_id,
                    state.attributes["friendly_name"] if state else "-",
                    device.name if device else "-",
                    str(not item.disabled),
                )
            )
        )
    return sorted(rows)


@pytest.mark.parametrize("language", ["en", "de", "fr", "it"])
async def test_ids_and_names_are_those_of_1_2_1(
    hass: HomeAssistant, memory_master: FakeMaster, language: str
) -> None:
    memory_master.weather = WEATHER_EXAMPLE
    rows = await entity_table(hass, language)
    for row in rows:
        print(f"TABLE|{language}|{row}")
    assert rows == expected(language)
