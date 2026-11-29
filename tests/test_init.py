"""Test pod_point setup process."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
import homeassistant.util.dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.pod_point import (
    PodPointDataUpdateCoordinator,
    async_unload_entry,
)
from custom_components.pod_point.const import CONF_CURRENCY, DEFAULT_SCAN_INTERVAL, DOMAIN
from custom_components.pod_point.podpointclient.factories import PodFactory

from .const import MOCK_CONFIG
from .fixtures import POD_COMPLETE_FIXTURE


# We can pass fixtures as defined in conftest.py to tell pytest to use the fixture
# for a given test. We can also leverage fixtures and mocks that are available in
# Home Assistant using the pytest_homeassistant_custom_component plugin.
# Assertions allow you to verify that the return value of whatever is on the left
# side of the assertion matches with the right side.
@pytest.mark.asyncio
async def test_setup_unload_and_reload_entry(hass, bypass_get_data):
    """Test entry setup and unload."""
    # Create a mock entry so we don't have to go through config flow
    config_entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG, entry_id="test")
    config_entry.add_to_hass(hass)

    # Set up the entry and assert that the values set during setup are where we expect
    # them to be. Because we have patched the BlueprintDataUpdateCoordinator.async_get_data
    # call, no code from custom_components/integration_blueprint/api.py actually runs.

    await hass.config_entries.async_setup(config_entry.entry_id)
    assert DOMAIN in hass.data and config_entry.entry_id in hass.data[DOMAIN]
    assert (
        type(hass.data[DOMAIN][config_entry.entry_id]) == PodPointDataUpdateCoordinator
    )

    # Reload the entry and assert that the data from above is still there
    # 28 Nov 2026 clean-up (P9-1): reloaded by Home Assistant; the integration's own async_reload_entry is gone
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    assert DOMAIN in hass.data and config_entry.entry_id in hass.data[DOMAIN]
    assert (
        type(hass.data[DOMAIN][config_entry.entry_id]) == PodPointDataUpdateCoordinator
    )

    # Unload the entry and verify that the data has been removed
    assert await async_unload_entry(hass, config_entry)
    assert config_entry.entry_id not in hass.data[DOMAIN]


# Test that when config is not ready, the expecting error is raised
@pytest.mark.asyncio
async def test_setup_entry_exception(hass, error_on_get_data):
    """Test ConfigEntryNotReady when API raises an exception during entry setup."""
    config_entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG, entry_id="test")
    config_entry.add_to_hass(hass)

    # In this case we are testing the condition where async_setup_entry raises
    # ConfigEntryNotReady using the `error_on_get_data` fixture which simulates
    # an error.
    # 28 Nov 2026 clean-up (P9-4): set up through Home Assistant, which since 2025.11 refuses
    # async_config_entry_first_refresh outside its own setup; ConfigEntryNotReady leaves the entry to retry
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


def pod_point_states(hass, entry):
    """The states of every entity the entry registered."""
    registry = er.async_get(hass)
    return [
        hass.states.get(e.entity_id)
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    ]


# 28 Nov 2026 clean-up (P9-1): saving the options dialog (a different currency) used to unload the entry and
# run setup again outside Home Assistant's, which raised and left the entry Loaded with every entity unavailable; a
# Reload by hand then failed to unload, and only a restart brought it back.
@pytest.mark.asyncio
async def test_options_save_reloads_the_entry(hass, bypass_get_data):
    """Saving the options reloads the entry through Home Assistant, with the new options."""
    entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG, entry_id="test")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    first = hass.data[DOMAIN][entry.entry_id]
    assert not entry.update_listeners

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(
        flow["flow_id"], user_input={CONF_CURRENCY: "NOK"}
    )
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert hass.data[DOMAIN][entry.entry_id] is not first
    states = pod_point_states(hass, entry)
    assert states and all(s is not None and s.state != STATE_UNAVAILABLE for s in states)
    total_cost = hass.states.get("sensor.psl_123456_total_cost")
    assert total_cost.attributes["unit_of_measurement"] == "NOK"

    # and a Reload by hand afterwards still works
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


# 28 Nov 2026 clean-up (P9-2): an account set up before its charger is linked (client 1.7.2 allows it) had no
# entities, so its coordinator never polled again, and a charger linked later got no entities until a restart.
@pytest.mark.asyncio
async def test_charger_linked_after_setup_gets_its_entities(hass, bypass_get_data):
    """The next poll after the charger is linked reloads the entry, and its entities appear."""
    pods = []  # the account starts with no charger
    with patch(
        "custom_components.pod_point.podpointclient.client.PodPointClient.async_get_all_pods",
        side_effect=lambda *args, **kwargs: list(pods),
    ):
        entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG, entry_id="test")
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert pod_point_states(hass, entry) == []

        # The charger is linked in the Pod Home app; the next scheduled poll finds it
        pods.extend(PodFactory().build_pods({"pods": [POD_COMPLETE_FIXTURE]}))
        async_fire_time_changed(
            hass, dt_util.utcnow() + timedelta(seconds=DEFAULT_SCAN_INTERVAL + 1)
        )
        await hass.async_block_till_done()

        assert entry.state is ConfigEntryState.LOADED
        allowed = hass.states.get("switch.psl_123456_charging_allowed")
        cable = hass.states.get("binary_sensor.psl_123456_cable_status")
        assert allowed is not None and allowed.state != STATE_UNAVAILABLE
        assert cable is not None and cable.state != STATE_UNAVAILABLE
