"""Local configuration UI, compiled into the ESP32 firmware."""
from pathlib import Path
import gzip

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.components import esp32, socket
from esphome.const import CONF_ID
from esphome.core import CORE

AUTO_LOAD = ["json"]
DEPENDENCIES = ["esp32", "wifi", "api"]
ns = cg.esphome_ns.namespace("ksicht_web")
KsichtWeb = ns.class_("KsichtWeb", cg.Component)

def _sockets(config):
    socket.consume_sockets(6, "ksicht_web", socket.SocketType.TCP)(config)
    return socket.consume_sockets(1, "ksicht_web", socket.SocketType.TCP_LISTEN)(config)


CONFIG_SCHEMA = cv.All(cv.Schema({
    cv.GenerateID(): cv.declare_id(KsichtWeb),
    cv.Required("initial_ssid"): cv.string,
    cv.Required("initial_wifi_password"): cv.string,
    cv.Required("initial_api_key"): cv.string,
    cv.Required("initial_ota_password"): cv.string,
}).extend(cv.COMPONENT_SCHEMA), _sockets)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    for key, source in (("wifi_ssid", "initial_ssid"), ("wifi_password", "initial_wifi_password"),
                        ("api_key", "initial_api_key"), ("ota_password", "initial_ota_password")):
        cg.add(var.set_initial(key, config[source]))
    for index, name in enumerate(("index.html", "app.css", "app.js")):
        content = Path(CORE.relative_config_path("web", name)).read_bytes()
        compressed = gzip.compress(content, mtime=0)
        symbol = "ksicht_asset_" + str(index)
        cg.add_global(cg.RawStatement(
            f"static const uint8_t {symbol}[] PROGMEM = {{{','.join(map(str, compressed))}}};"))
        cg.add(var.set_asset(index, cg.RawExpression(symbol), len(compressed)))
    esp32.include_builtin_idf_component("esp_http_client")
    esp32.include_builtin_idf_component("esp_http_server")
    esp32.add_idf_component(name="espressif/esp_websocket_client", ref="1.8.0")
    cg.add_define("USE_WIFI_MANUAL_IP")
    esp32.add_idf_sdkconfig_option("CONFIG_MBEDTLS_CERTIFICATE_BUNDLE", True)
    esp32.add_idf_sdkconfig_option("CONFIG_HTTPD_MAX_REQ_HDR_LEN", 2048)
