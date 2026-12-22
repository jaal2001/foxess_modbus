import uuid
from datetime import datetime
from datetime import timezone
from typing import Any
from typing import Awaitable
from typing import Callable

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers.selector import selector

from ..const import CONFIG_ENTRY_TITLE
from ..const import CONFIG_SAVE_TIME
from ..const import DOMAIN
from ..const import INVERTERS
from ..energy_dashboard import REQUEST
from ..energy_dashboard import selection_fields
from ..inverter_adapters import ADAPTERS
from ..inverter_adapters import InverterAdapter
from ..inverter_adapters import InverterAdapterType
from .adapter_flow_segment import AdapterFlowSegment
from .flow_handler_mixin import FlowHandlerMixin
from .inverter_data import InverterData
from .options_handler import OptionsHandler


class FlowHandler(FlowHandlerMixin, config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for foxess_modbus."""

    VERSION = 7

    def __init__(self) -> None:
        """Initialize."""
        self._inverter_data = InverterData()
        self._all_inverters: list[InverterData] = []

        self._adapter_segment: AdapterFlowSegment | None = None

    async def async_step_user(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle a flow initialized by the user."""

        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        return await self.async_step_select_adapter_type()

    async def async_step_select_adapter_type(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        async def adapter_segment_complete() -> ConfigFlowResult:
            self._adapter_segment = None
            return await self.async_step_friendly_name()

        if self._adapter_segment is None:
            self._adapter_segment = AdapterFlowSegment(
                self, self._inverter_data, self._all_inverters, adapter_segment_complete
            )
        return await self._adapter_segment.async_step_select_adapter_type(user_input)

    async def async_step_select_adapter_model(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._adapter_segment is not None
        return await self._adapter_segment.async_step_select_adapter_model(user_input)

    async def async_step_tcp_adapter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._adapter_segment is not None
        return await self._adapter_segment.async_step_tcp_adapter(user_input)

    async def async_step_serial_adapter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._adapter_segment is not None
        return await self._adapter_segment.async_step_serial_adapter(user_input)

    async def async_step_friendly_name(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Let the user enter a friendly name for their inverter"""

        async def friendly_name_complete() -> ConfigFlowResult:
            self._all_inverters.append(self._inverter_data)
            self._inverter_data = InverterData()
            return await self.async_step_add_another_inverter()

        return await self.friendly_name_step(
            user_input, self._inverter_data, self._all_inverters, friendly_name_complete
        )

    async def async_step_add_another_inverter(self, _user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Let the user choose whether to add another inverter"""

        options = ["select_adapter_type", "energy"]
        return self.async_show_menu(step_id="add_another_inverter", menu_options=options)

    async def async_step_energy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Let the user choose whether to set up the energy dashboard"""

        async def body(user_input: dict[str, Any]) -> ConfigFlowResult:
            config = self._create_entry_data()
            if user_input["energy_dashboard"]:
                keys = {str(i): key for i, key in enumerate(config[INVERTERS])}
                config[REQUEST] = {
                    "batteries": [keys[k] for k in user_input.get("batteries", []) if k in keys],
                    "meter": keys.get(user_input.get("meter", "none")),
                }
            return self.async_create_entry(title=CONFIG_ENTRY_TITLE, data=config)

        labels = {
            str(i): f"{i + 1}. {inv.friendly_name or inv.inverter_model}" for i, inv in enumerate(self._all_inverters)
        }
        schema = vol.Schema(
            {
                vol.Required("energy_dashboard", default=False): bool,
                **selection_fields(labels, list(labels), list(labels)),
            }
        )

        return await self.with_default_form(
            body,
            user_input,
            "energy",
            schema,
            description_placeholders={
                "energy_link": "https://my.home-assistant.io/redirect/config_energy",
            },
        )

    def _create_entry_data(self) -> dict[str, Any]:
        """Create the config entry for all inverters in self._all_inverters"""

        entry: dict[str, Any] = {INVERTERS: {}}
        for inverter in self._all_inverters:
            inverter_config = self._inverter_data_to_dict(inverter)
            entry[INVERTERS][str(uuid.uuid4())] = inverter_config
        entry[CONFIG_SAVE_TIME] = datetime.now(timezone.utc)
        return entry

    async def _select_adapter_model_helper(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        adapter_type: InverterAdapterType,
        complete_callback: Callable[[InverterAdapter], Awaitable[ConfigFlowResult]],
        description_placeholders: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """Helper used in the steps which let the user select their adapter model"""

        async def body(user_input: dict[str, Any]) -> ConfigFlowResult:
            return await complete_callback(ADAPTERS[user_input["adapter_id"]])

        adapters = [x for x in ADAPTERS.values() if x.adapter_type == adapter_type]

        schema = vol.Schema(
            {
                vol.Required("adapter_id"): selector(
                    {
                        "select": {
                            "options": [x.adapter_id for x in adapters],
                            "translation_key": "inverter_adapter_models",
                        }
                    }
                )
            }
        )

        return await self.with_default_form(
            body,
            user_input,
            step_id,
            schema,
            description_placeholders=description_placeholders,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow for this handler."""
        return OptionsHandler(config_entry)
