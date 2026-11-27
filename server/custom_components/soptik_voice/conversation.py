"""A Czech conversation entity which forwards text only, without HA intents."""
import secrets
from homeassistant.components import conversation
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from .bridge_client import BridgeClient, BridgeClientError


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback):
    async_add_entities([SoptikConversation(entry)])


class SoptikConversation(conversation.ConversationEntity):
    _attr_has_entity_name = True
    _attr_name = "Soptík – hlas"
    _attr_supported_features = conversation.ConversationEntityFeature(0)

    def __init__(self, entry):
        self._attr_unique_id = entry.entry_id
        self.client: BridgeClient = entry.runtime_data

    @property
    def supported_languages(self):
        return ["cs"]

    async def async_process(self, user_input):
        response = intent.IntentResponse(language=user_input.language)
        try:
            result = await self.client.turn(user_input.text, user_input.conversation_id)
        except BridgeClientError as error:
            message = "Teď nemám spojení. Zkus to prosím za chvíli."
            if error.code == "busy":
                message = "Ještě vyřizuji předchozí dotaz. Zkus to prosím za chvíli."
            response.async_set_error(intent.IntentResponseErrorCode.UNKNOWN, message)
            return conversation.ConversationResult(response=response,
                conversation_id=error.conversation_id or secrets.token_hex(16))
        response.async_set_speech(result["text"])
        return conversation.ConversationResult(response=response,
            conversation_id=result["conversation_id"], continue_conversation=False)
