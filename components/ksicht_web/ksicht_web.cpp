#include "ksicht_web.h"
#include "esphome/core/log.h"
#include "esphome/core/application.h"
#include <nvs.h>
#include <esp_http_client.h>
#include <esp_crt_bundle.h>
#include <esp_ota_ops.h>
#include <mbedtls/base64.h>
#include <lwip/inet.h>
#include <cmath>
#include <cstdlib>
#include <memory>

namespace esphome::ksicht_web {
static const char *TAG = "ksicht_web";
static constexpr size_t MAX_BODY = 20000;
// Keep the WS transport, JSON parsing and HTTP response within internal RAM
// even when a peer returns an unexpectedly large integration list.
static constexpr size_t MAX_PROXY_BODY = 16384;
// ESPHome's generic serializer caps large objects at 5120 bytes. Certificates
// and integration credentials need a bounded, complete configuration document.
static std::string build_json(const std::function<void(JsonObject)> &fill) {
#ifdef USE_PSRAM
  static json::SpiRamAllocator allocator;
  JsonDocument document(&allocator);
#else
  JsonDocument document;
#endif
  fill(document.to<JsonObject>());
  std::string result;
  serializeJson(document, result);
  return result;
}
static const Field FIELDS[] = {
  {"device_label", 's', "Soptíkův ksicht", 1, 64, false, false},
  {"brightness_day", 'n', "55", 1, 100, false, false},
  {"brightness_night", 'n', "12", 1, 100, false, false},
  {"night_mode", 'b', "false", 0, 0, false, false},
  {"privacy", 'b', "false", 0, 0, false, false},
  {"mirror_x", 'b', "true", 0, 0, false, false},
  {"mirror_y", 'b', "false", 0, 0, false, false},
  {"swap_xy", 'b', "false", 0, 0, false, false},
  {"invert_colors", 'b', "true", 0, 0, false, false},
  {"bgr", 'b', "true", 0, 0, false, false},
  {"fps", 'n', "12", 5, 25, false, false},
  {"animations", 'b', "true", 0, 0, false, false},
  {"show_status", 'b', "true", 0, 0, false, false},
  {"blink_period", 'n', "4700", 1000, 20000, false, false},
  {"volume", 'n', "75", 0, 100, false, false},
  {"volume_limit", 'n', "90", 1, 100, false, false},
  {"mic_gain", 'n', "4", 1, 64, false, false},
  {"noise_suppression", 'n', "0", 0, 4, false, false},
  {"auto_gain", 'n', "0", 0, 31, false, false},
  {"volume_multiplier", 'n', "1", 0.1, 10, false, false},
  {"record_limit", 'n', "30", 3, 120, false, false},
  {"response_timeout", 'n', "60", 5, 180, false, false},
  {"conversation_timeout", 'n', "300", 0, 3600, false, false},
  {"silence_detection", 'b', "false", 0, 0, false, false},
  {"button_long_ms", 'n', "1000", 500, 5000, false, false},
  {"button_min_ms", 'n', "40", 20, 200, false, false},
  {"wifi_ssid", 's', "", 1, 32, false, true},
  {"wifi_password", 's', "", 0, 64, true, true},
  {"wifi_hidden", 'b', "false", 0, 0, false, true},
  {"wifi_power", 'n', "20", 8.5, 20.5, false, true},
  {"wifi_power_save", 's', "none", 1, 8, false, true},
  {"ap_ssid", 's', "Soptik-Nastaveni", 1, 32, false, true},
  {"ap_password", 's', "", 0, 63, true, true},
  {"ap_timeout", 'n', "60", 10, 300, false, true},
  {"dhcp", 'b', "true", 0, 0, false, true},
  {"ip", 's', "", 0, 15, false, true},
  {"gateway", 's', "", 0, 15, false, true},
  {"subnet", 's', "255.255.255.0", 0, 15, false, true},
  {"dns1", 's', "", 0, 15, false, true},
  {"dns2", 's', "", 0, 15, false, true},
  {"api_key", 's', "", 44, 44, true, true},
  {"api_port", 'n', "6053", 1, 65535, false, true},
  {"web_port", 'n', "80", 1, 65535, false, true},
  {"ota_port", 'n', "3232", 1, 65535, false, true},
  {"ota_password", 's', "", 8, 64, true, true},
  {"ha_url", 's', "http://192.168.0.250:8123", 0, 256, false, false},
  {"ha_token", 's', "", 0, 4096, true, false},
  {"ha_ca", 's', "", 0, 4096, false, false},
  {"ha_pipeline_id", 's', "", 0, 128, false, false},
  {"ha_device_entry_id", 's', "", 0, 128, false, false},
  {"ha_bridge_entry_id", 's', "", 0, 128, false, false},
  {"ha_satellite_entity", 's', "select.soptikuv_ksicht_assistant", 1, 128, false, false},
  {"bridge_url", 's', "https://192.168.0.245:18790", 0, 256, false, false},
  {"bridge_token", 's', "", 0, 512, true, false},
  {"bridge_certificate", 's', "", 0, 4096, false, false},
};

static const Field *field(const std::string &key) {
  for (const auto &f : FIELDS) if (key == f.key) return &f;
  return nullptr;
}
static bool origin_url(const std::string &url) {
  if (url.empty()) return true;
  size_t begin = url.rfind("https://", 0) == 0 ? 8 : (url.rfind("http://", 0) == 0 ? 7 : 0);
  if (!begin || url.size() <= begin) return false;
  return url.find_first_of("/@?#\\ \r\n\t", begin) == std::string::npos;
}

KsichtWeb::KsichtWeb() { for (const auto &f : FIELDS) values_[f.key] = f.initial; }
std::string KsichtWeb::text(const std::string &key) const {
  std::lock_guard<std::mutex> guard(mutex_);
  auto it = values_.find(key);
  return it == values_.end() ? "" : it->second;
}
float KsichtWeb::number(const std::string &key) const { return strtof(text(key).c_str(), nullptr); }
std::array<uint8_t, 32> KsichtWeb::api_psk() const {
  std::array<uint8_t, 32> result{}; size_t size;
  auto key = text("api_key");
  mbedtls_base64_decode(result.data(), result.size(), &size, reinterpret_cast<const uint8_t *>(key.data()), key.size());
  return result;
}

std::string KsichtWeb::serialize_(const Values &values, bool secrets, bool portable) const {
  return build_json([&](JsonObject root) {
    root["version"] = 1;
    JsonObject config = root["config"].to<JsonObject>();
    JsonObject configured = root["configured"].to<JsonObject>();
    for (const auto &f : FIELDS) {
      const auto &value = values.at(f.key);
      if (f.secret) {
        configured[f.key] = !value.empty();
        bool integration_token = std::string(f.key) == "ha_token" || std::string(f.key) == "bridge_token";
        config[f.key] = secrets && !(portable && integration_token) ? value : "";
      }
      else if (f.type == 'b') config[f.key] = value == "true";
      else if (f.type == 'n') config[f.key] = strtof(value.c_str(), nullptr);
      else config[f.key] = value;
    }
  });
}

bool KsichtWeb::validate_(const Values &values, std::string &error) const {
  for (const auto &f : FIELDS) {
    const auto &value = values.at(f.key);
    if (value.find('\0') != std::string::npos) { error = f.key; return false; }
    if (f.type == 's' && (value.size() < f.minimum || value.size() > f.maximum)) { error = f.key; return false; }
    if (f.type == 'b' && value != "true" && value != "false") { error = f.key; return false; }
    if (f.type == 'n') {
      char *end;
      float number = strtof(value.c_str(), &end);
      if (value.empty() || *end || !std::isfinite(number) || number < f.minimum || number > f.maximum ||
          (std::string(f.key) != "volume_multiplier" && std::string(f.key) != "wifi_power" && number != floorf(number))) {
        error = f.key; return false;
      }
    }
  }
  auto get = [&](const char *key) -> const std::string & { return values.at(key); };
  for (auto key : {"ha_url", "bridge_url"}) if (!origin_url(get(key))) { error = key; return false; }
  if (get("ha_satellite_entity").rfind("select.soptikuv_ksicht", 0) != 0 ||
      get("ha_satellite_entity").find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_.") != std::string::npos) {
    error = "ha_satellite_entity"; return false;
  }
  if (get("wifi_power_save") != "none" && get("wifi_power_save") != "light" && get("wifi_power_save") != "high") { error = "wifi_power_save"; return false; }
  for (auto key : {"wifi_password", "ap_password"}) {
    if (!get(key).empty() && get(key).size() < 8) { error = key; return false; }
  }
  auto port = [&](const char *key) { return strtof(get(key).c_str(), nullptr); };
  if (port("api_port") == port("web_port") || port("ota_port") == port("web_port") || port("api_port") == port("ota_port")) {
    error = "web_port"; return false;
  }
  if (!get("bridge_url").empty() && get("bridge_url").rfind("https://", 0) != 0) { error = "bridge_url"; return false; }
  for (auto key : {"ip", "gateway", "subnet", "dns1", "dns2"}) {
    in_addr address{};
    if ((!get(key).empty() || (get("dhcp") == "false" && std::string(key).rfind("dns", 0) != 0)) &&
        inet_pton(AF_INET, get(key).c_str(), &address) != 1) { error = key; return false; }
  }
  if (!get("subnet").empty()) {
    in_addr address{}; inet_pton(AF_INET, get("subnet").c_str(), &address);
    uint32_t inverse = ~ntohl(address.s_addr);
    if (address.s_addr == 0 || (inverse & (inverse + 1)) != 0) { error = "subnet"; return false; }
  }
  size_t length = 0;
  uint8_t decoded[33];
  auto &key = get("api_key");
  if (mbedtls_base64_decode(decoded, sizeof(decoded), &length,
      reinterpret_cast<const uint8_t *>(key.data()), key.size()) != 0 || length != 32) { error = "api_key"; return false; }
  auto &password = get("wifi_password");
  if (!password.empty() && password.size() < 8) { error = "wifi_password"; return false; }
  return true;
}

bool KsichtWeb::persist_(const Values &values, uint32_t revision) {
  std::string payload = serialize_(values, true);
  nvs_handle_t handle;
  if (nvs_open("ksicht_web", NVS_READWRITE, &handle) != ESP_OK) return false;
  esp_err_t result = nvs_set_blob(handle, "config", payload.c_str(), payload.size() + 1);
  if (result == ESP_OK) result = nvs_set_u32(handle, "revision", revision);
  if (result == ESP_OK) result = nvs_commit(handle);
  nvs_close(handle);
  return result == ESP_OK;
}

void KsichtWeb::setup() {
  nvs_handle_t handle;
  if (nvs_open("ksicht_web", NVS_READONLY, &handle) != ESP_OK) return;
  size_t size = 0;
  if (nvs_get_blob(handle, "config", nullptr, &size) == ESP_OK && size > 1 && size <= MAX_BODY) {
    std::vector<char> buffer(size);
    if (nvs_get_blob(handle, "config", buffer.data(), &size) == ESP_OK) {
      bool success = false;
      json::parse_json(buffer.data(), [&](JsonObject root) { update_(root, true, success); return success; });
      if (!success) ESP_LOGE(TAG, "Stored settings invalid; using firmware defaults");
    }
  }
  nvs_get_u32(handle, "revision", &revision_);
  nvs_close(handle);
}

void KsichtWeb::start() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.stack_size = 16384;
  config.server_port = uint16_t(number("web_port"));
  config.max_open_sockets = 4;
  config.lru_purge_enable = true;
  config.recv_wait_timeout = 5;
  config.send_wait_timeout = 5;
  config.uri_match_fn = httpd_uri_match_wildcard;
  if (httpd_start(&server_, &config) != ESP_OK) {
    ESP_LOGE(TAG, "Cannot start configuration web"); mark_failed(); return;
  }
  httpd_uri_t handler{};
  handler.uri = "/*"; handler.handler = http_handler_; handler.user_ctx = this;
  handler.method = HTTP_GET; httpd_register_uri_handler(server_, &handler);
  handler.method = HTTP_POST; httpd_register_uri_handler(server_, &handler);
  started_ = true;
  if (apply_) apply_();
  ESP_LOGI(TAG, "Configuration web ready on port %u", config.server_port);
}

void KsichtWeb::remember(const std::string &key, const std::string &value) {
  if (!started_) return;
  std::lock_guard<std::mutex> guard(mutex_);
  const auto *f = field(key);
  if (!f || f->secret || f->reboot || values_[key] == value) return;
  values_[key] = value;
  revision_++;
  save_at_ = millis() + 1500;
}

void KsichtWeb::loop() {
  if (!started_) return;
  bool apply = false;
  std::string action;
  {
    std::lock_guard<std::mutex> guard(mutex_);
    apply = apply_pending_; apply_pending_ = false;
    if (!actions_.empty()) { action = actions_.front(); actions_.pop_front(); }
    if (save_at_ && static_cast<int32_t>(millis() - save_at_) >= 0) {
      if (!persist_(values_, revision_)) ESP_LOGE(TAG, "Cannot persist runtime setting");
      save_at_ = 0;
    }
    if (job_.finished && millis() - job_.finished > 60000) job_.body.clear();
  }
  if (apply && apply_) apply_();
  if (!action.empty()) {
    if (action == "reset_config") {
      nvs_handle_t handle;
      if (nvs_open("ksicht_web", NVS_READWRITE, &handle) == ESP_OK) {
        nvs_erase_all(handle); nvs_commit(handle); nvs_close(handle);
      }
      this->set_timeout("web_restart", 400, []() { esp_ota_mark_app_valid_cancel_rollback(); App.safe_reboot(); });
    } else if (action == "restart") {
      // An intentional restart from a working UI is not a failed OTA boot.
      this->set_timeout("web_restart", 400, []() { esp_ota_mark_app_valid_cancel_rollback(); App.safe_reboot(); });
    }
    else if (action_) action_(action);
  }
  if (millis() - status_at_ >= 500 && status_) {
    auto result = status_();
    std::lock_guard<std::mutex> guard(mutex_);
    status_json_ = std::move(result); status_at_ = millis();
  }
}

std::string KsichtWeb::update_(JsonObject root, bool loading, bool &success) {
  auto fail = [](const std::string &message) { return build_json([&](JsonObject obj) { obj["error"] = message; }); };
  if (root["version"].is<int>() && root["version"].as<int>() != 1) return fail("unsupported_version");
  if (!root["config"].is<JsonObject>()) return fail("missing_config");
  std::lock_guard<std::mutex> guard(mutex_);
  if (!loading && (!root["revision"].is<uint32_t>() || root["revision"].as<uint32_t>() != revision_)) return fail("revision_conflict");
  Values candidate = values_;
  for (JsonPair item : root["config"].as<JsonObject>()) {
    const auto *f = field(item.key().c_str());
    if (!f) return fail(std::string("unknown_field:") + item.key().c_str());
    if (f->type == 's') {
      if (!item.value().is<const char *>()) return fail(std::string("invalid_field:") + f->key);
      std::string value = item.value().as<std::string>();
      if (f->secret && value.empty() && !loading) continue;
      candidate[f->key] = value;
    } else if (f->type == 'b') {
      if (!item.value().is<bool>()) return fail(std::string("invalid_field:") + f->key);
      candidate[f->key] = item.value().as<bool>() ? "true" : "false";
    } else {
      if (!item.value().is<float>() || item.value().is<bool>()) return fail(std::string("invalid_field:") + f->key);
      candidate[f->key] = item.value().as<std::string>();
    }
  }
  if (root["clear_secrets"].is<JsonArray>()) for (JsonVariant key : root["clear_secrets"].as<JsonArray>()) {
    auto *f = field(key.as<std::string>());
    if (!f || !f->secret || std::string(f->key) == "api_key" || std::string(f->key) == "ota_password") return fail("invalid_secret_clear");
    candidate[f->key] = "";
  }
  std::string error;
  // Never carry an existing credential to a newly supplied recipient.
  if (!loading) for (const auto &[url, token] : {std::pair{"ha_url", "ha_token"}, std::pair{"bridge_url", "bridge_token"}}) {
    if (candidate[url] != values_[url] && (!root["config"][token].is<const char *>() || root["config"][token].as<std::string>().empty())) candidate[token] = "";
  }
  if (!validate_(candidate, error)) return fail("invalid_field:" + error);
  bool reboot = false;
  for (const auto &f : FIELDS) if (f.reboot && candidate[f.key] != values_[f.key]) reboot = true;
  if (!loading && !persist_(candidate, revision_ + 1)) return fail("storage_failed");
  values_ = std::move(candidate);
  if (!loading) { revision_++; reboot_required_ |= reboot; apply_pending_ = true; save_at_ = 0; }
  success = true;
  return build_json([&](JsonObject obj) { obj["ok"] = true; obj["revision"] = revision_; obj["reboot_required"] = reboot_required_; });
}

bool KsichtWeb::read_body_(httpd_req_t *request, std::string &body) {
  if (request->content_len < 1 || request->content_len > MAX_BODY) { send_(request, 413, "{\"error\":\"body_size\"}"); return false; }
  char content_type[80]{};
  httpd_req_get_hdr_value_str(request, "Content-Type", content_type, sizeof(content_type));
  if (std::string(content_type).rfind("application/json", 0) != 0) { send_(request, 415, "{\"error\":\"json_required\"}"); return false; }
  body.resize(request->content_len);
  size_t read = 0;
  while (read < body.size()) {
    int length = httpd_req_recv(request, body.data() + read, body.size() - read);
    if (length <= 0) { send_(request, 400, "{\"error\":\"incomplete_body\"}"); return false; }
    read += length;
  }
  return true;
}

void KsichtWeb::send_(httpd_req_t *request, int status, const std::string &body, const char *type) {
  const char *code = status == 200 ? "200 OK" : status == 202 ? "202 Accepted" : status == 400 ? "400 Bad Request" :
      status == 404 ? "404 Not Found" : status == 409 ? "409 Conflict" : status == 413 ? "413 Payload Too Large" :
      status == 415 ? "415 Unsupported Media Type" : status == 503 ? "503 Service Unavailable" : "500 Internal Server Error";
  httpd_resp_set_status(request, code);
  httpd_resp_set_type(request, type);
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  httpd_resp_set_hdr(request, "X-Content-Type-Options", "nosniff");
  httpd_resp_send(request, body.data(), body.size());
}

esp_err_t KsichtWeb::http_handler_(httpd_req_t *request) {
  static_cast<KsichtWeb *>(request->user_ctx)->handle_http_(request);
  return ESP_OK;
}

void KsichtWeb::handle_http_(httpd_req_t *raw) {
  std::string path = raw->uri;
  auto query = path.find('?');
  if (query != std::string::npos) path.resize(query);
  if (raw->method == HTTP_GET) {
    for (int i = 0; i < 3; i++) if (path == (i == 0 ? "/" : i == 1 ? "/app.css" : "/app.js")) {
      httpd_resp_set_type(raw, i == 0 ? "text/html; charset=utf-8" : i == 1 ? "text/css" : "application/javascript");
      httpd_resp_set_hdr(raw, "Content-Encoding", "gzip");
      httpd_resp_set_hdr(raw, "Cache-Control", "no-cache");
      httpd_resp_set_hdr(raw, "X-Content-Type-Options", "nosniff");
      httpd_resp_send(raw, reinterpret_cast<const char *>(assets_[i].data), assets_[i].size); return;
    }
    if (path == "/api/config") {
      std::string payload;
      {
        std::lock_guard<std::mutex> guard(mutex_);
        payload = serialize_(values_, false);
        payload.pop_back();
        payload += ",\"revision\":" + std::to_string(revision_) + ",\"reboot_required\":" + (reboot_required_ ? "true}" : "false}");
      }
      send_(raw, 200, payload); return;
    }
    if (path == "/api/status") { std::lock_guard<std::mutex> guard(mutex_); send_(raw, 200, status_json_); return; }
    if (path == "/api/ha/job") {
      std::lock_guard<std::mutex> guard(mutex_);
      std::string payload = build_json([&](JsonObject root) {
        root["id"] = job_.id; root["busy"] = job_.busy; root["status"] = job_.status; root["body"] = job_.body;
      });
      send_(raw, 200, payload); return;
    }
    send_(raw, 404, "{\"error\":\"not_found\"}"); return;
  }
  if (raw->method != HTTP_POST) { send_(raw, 400, "{\"error\":\"method\"}"); return; }
  std::string body;
  if (!read_body_(raw, body)) return;
  bool handled = json::parse_json(body, [&](JsonObject root) {
    if (path == "/api/config") {
      bool success = false;
      auto result = update_(root, false, success);
      send_(raw, success ? 200 : result.find("revision_conflict") != std::string::npos ? 409 : 400, result); return true;
    }
    if (path == "/api/export") {
      std::lock_guard<std::mutex> guard(mutex_);
      send_(raw, 200, serialize_(values_, root["include_secrets"] == true, true)); return true;
    }
    if (path == "/api/ha/request") { proxy_(raw, root); return true; }
    if (path == "/api/ha/ws") { proxy_(raw, root, true); return true; }
    if (path == "/api/action") {
      const std::string action = root["action"] | "";
      static const char *allowed[] = {"ptt", "cancel", "speaker_test", "microphone_test", "restart", "reset_context", "reset_config"};
      bool valid = false;
      for (auto name : allowed) if (action == name) valid = true;
      if (!valid) { send_(raw, 400, "{\"error\":\"unknown_action\"}"); return true; }
      std::lock_guard<std::mutex> guard(mutex_);
      if (actions_.size() >= 4) { send_(raw, 409, "{\"error\":\"busy\"}"); return true; }
      actions_.push_back(action); send_(raw, 202, "{\"queued\":true}"); return true;
    }
    send_(raw, 404, "{\"error\":\"not_found\"}"); return true;
  });
  if (!handled) send_(raw, 400, "{\"error\":\"invalid_json\"}");
}

void KsichtWeb::proxy_(httpd_req_t *request, JsonObject body, bool websocket) {
  std::lock_guard<std::mutex> guard(mutex_);
  if (job_.busy) { send_(request, 409, "{\"error\":\"busy\"}"); return; }
  if (values_["ha_token"].empty() || values_["ha_url"].empty()) { send_(request, 400, "{\"error\":\"ha_not_configured\"}"); return; }
  std::string path = body["path"] | "";
  std::string method = body["method"] | "POST";
  std::string handler;
  const std::string flow_prefix = "/api/config/config_entries/";
  bool allowed = websocket || path == flow_prefix + "flow" || path == flow_prefix + "options/flow" ||
      path == "/api/states/" + values_["ha_satellite_entity"] ||
      path.rfind(flow_prefix + "flow/", 0) == 0 || path.rfind(flow_prefix + "options/flow/", 0) == 0;
  if (!allowed || path.find("..") != std::string::npos || path.find_first_of("?#\\\r\n") != std::string::npos ||
      (method != "POST" && method != "GET")) { send_(request, 400, "{\"error\":\"invalid_ha_request\"}"); return; }
  if (!websocket && path == flow_prefix + "flow") {
    handler = body["data"]["handler"] | "";
    if (handler != "esphome" && handler != "wyoming" && handler != "soptik_voice") {
      send_(request, 400, "{\"error\":\"unsupported_integration\"}"); return;
    }
    if (body["data"]["entry_id"].is<const char *>()) {
      auto entry = entries_.find(body["data"]["entry_id"].as<std::string>());
      if (entry == entries_.end() || entry->second != handler) {
        send_(request, 400, "{\"error\":\"unknown_entry\"}"); return;
      }
    }
  }
  if (!websocket && path == flow_prefix + "options/flow") {
    auto entry = entries_.find(body["data"]["handler"].as<std::string>());
    if (entry == entries_.end()) { send_(request, 400, "{\"error\":\"unknown_entry\"}"); return; }
    handler = entry->second;
  }
  if (!websocket && path == "/api/states/" + values_["ha_satellite_entity"] && method != "GET") {
    send_(request, 400, "{\"error\":\"invalid_ha_request\"}"); return;
  }
  const std::string options_prefix = flow_prefix + "options/flow/";
  const std::string normal_prefix = flow_prefix + "flow/";
  if (!websocket && (path.rfind(normal_prefix, 0) == 0 || path.rfind(options_prefix, 0) == 0)) {
    auto flow_id = path.substr(path.rfind(options_prefix, 0) == 0 ? options_prefix.size() : normal_prefix.size());
    auto flow = flows_.find(flow_id);
    if (flow == flows_.end() || millis() - flow->second.created > 600000) {
      send_(request, 400, "{\"error\":\"unknown_flow\"}"); return;
    }
    handler = flow->second.handler;
    if (method == "POST" && handler == "soptik_voice") {
      auto input = body["data"].as<JsonObject>();
      std::string url = input["url"] | "";
      std::string token = input["token"] | "";
      if (!url.empty() && url != flow->second.origin && token.empty()) {
        send_(request, 400, "{\"error\":\"new_bridge_token_required\"}"); return;
      }
      if (token.empty() && url == values_["bridge_url"] && !values_["bridge_token"].empty()) input["token"] = values_["bridge_token"];
    }
    if (method == "POST" && handler == "esphome" && body["data"].containsKey("noise_psk") &&
        body["data"]["noise_psk"].as<std::string>().empty()) body["data"]["noise_psk"] = values_["api_key"];
  }
  if (websocket) {
    std::string type = body["type"] | "";
    static const char *allowed_types[] = {"assist_pipeline/pipeline/list", "assist_pipeline/pipeline/get", "assist_pipeline/pipeline/create",
      "assist_pipeline/pipeline/update", "conversation/agent/list", "stt/engine/list", "tts/engine/list", "tts/engine/voices", "config_entries/get", "call_service"};
    bool valid = false;
    for (auto name : allowed_types) if (type == name) valid = true;
    if (type == "config_entries/get") {
      std::string domain = body["domain"] | "";
      valid = domain == "esphome" || domain == "wyoming" || domain == "soptik_voice";
    }
    if (type == "call_service") valid = body["domain"] == "select" && body["service"] == "select_option" &&
      body["service_data"]["entity_id"].as<std::string>() == values_["ha_satellite_entity"] && body["service_data"]["option"].is<const char *>();
    if (!valid) { send_(request, 400, "{\"error\":\"unsupported_ha_command\"}"); return; }
    body["id"] = 1;
    method = "WS"; path = "/api/websocket";
  }
  auto *job = new ProxyRequest{this, job_.id + 1, values_["ha_url"] + path, values_["ha_token"], values_["ha_ca"], method, "", handler};
  if (websocket) {
    if (job->url.rfind("https://", 0) == 0) job->url.replace(0, 5, "wss");
    else job->url.replace(0, 4, "ws");
  }
  if (websocket) serializeJson(body, job->body);
  else serializeJson(body["data"], job->body);
  job_.id = job->id; job_.busy = true; job_.body.clear(); job_.status = 0; job_.finished = 0;
  if (xTaskCreate(proxy_task_, "ksicht_ha", 12288, job, 1, nullptr) != pdPASS) {
    delete job; job_.busy = false; send_(request, 503, "{\"error\":\"task_failed\"}"); return;
  }
  auto response = build_json([&](JsonObject obj) { obj["id"] = job_.id; });
  send_(request, 202, response);
}

void KsichtWeb::proxy_task_(void *argument) {
  auto *job = static_cast<ProxyRequest *>(argument);
  esp_http_client_config_t config{};
  config.url = job->url.c_str(); config.timeout_ms = 15000; config.disable_auto_redirect = true;
  config.method = job->method == "GET" ? HTTP_METHOD_GET : HTTP_METHOD_POST;
  config.buffer_size = 1024; config.buffer_size_tx = 1024;
  if (job->ca.empty()) config.crt_bundle_attach = esp_crt_bundle_attach;
  else config.cert_pem = job->ca.c_str();
  esp_http_client_handle_t client = job->method == "WS" ? nullptr : esp_http_client_init(&config);
  int status = 503;
  std::string result = "{\"error\":\"ha_connection_failed\"}";
  if (job->method == "WS") {
    websocket_request_(job, status, result);
  }
  if (client) {
    std::string authorization = "Bearer " + job->token;
    esp_http_client_set_header(client, "Authorization", authorization.c_str());
    esp_http_client_set_header(client, "Content-Type", "application/json");
    const size_t length = job->method == "GET" ? 0 : job->body.size();
    if (esp_http_client_open(client, length) == ESP_OK &&
        (!length || esp_http_client_write(client, job->body.data(), length) == static_cast<int>(length))) {
      esp_http_client_fetch_headers(client);
      status = esp_http_client_get_status_code(client);
      result.clear();
      char buffer[1024];
      int read;
      while ((read = esp_http_client_read(client, buffer, sizeof(buffer))) > 0) {
        if (result.size() + read > MAX_PROXY_BODY) { status = 502; result = "{\"error\":\"ha_response_too_large\"}"; break; }
        result.append(buffer, read);
      }
      if (read < 0 || !esp_http_client_is_complete_data_received(client)) {
        status = 503; result = "{\"error\":\"ha_response_incomplete\"}";
      }
    }
    esp_http_client_close(client); esp_http_client_cleanup(client);
  }
  auto *owner = job->owner;
  {
    // A config-flow response may contain credential defaults or entry data.
    // Keep those inside the device and return a scrubbed result to the UI.
    JsonDocument document = json::parse_json(reinterpret_cast<const uint8_t *>(result.data()), result.size());
    if (!document.isNull()) {
      auto root = document.as<JsonObject>();
      if (status >= 200 && status < 300 && job->method == "WS") {
        json::parse_json(job->body, [&](JsonObject command) {
          if (command["type"] == "config_entries/get" && document.is<JsonArray>()) {
            std::lock_guard<std::mutex> guard(owner->mutex_);
            for (JsonObject entry : document.as<JsonArray>()) {
              std::string domain = entry["domain"] | "";
              if (domain == "esphome" || domain == "wyoming" || domain == "soptik_voice") owner->entries_[entry["entry_id"].as<std::string>()] = domain;
            }
          }
          return true;
        });
      }
      if (status >= 200 && status < 300 && !job->handler.empty() && root["flow_id"].is<const char *>()) {
        std::string origin;
        for (JsonObject schema : root["data_schema"].as<JsonArray>()) {
          if (schema["name"] == "url") origin = schema["default"] | "";
        }
        std::lock_guard<std::mutex> guard(owner->mutex_);
        if (owner->flows_.size() >= 16) owner->flows_.erase(owner->flows_.begin());
        auto id = root["flow_id"].as<std::string>();
        auto existing = owner->flows_.find(id);
        if (origin.empty() && existing != owner->flows_.end()) origin = existing->second.origin;
        owner->flows_[id] = {job->handler, origin, millis()};
      }
      std::function<void(JsonVariant)> scrub = [&](JsonVariant value) {
        if (value.is<JsonObject>()) {
          auto object = value.as<JsonObject>();
          for (JsonPair item : object) {
            std::string key = item.key().c_str();
            if (key == "token" || key == "access_token" || key == "refresh_token" || key == "password" || key == "noise_psk") item.value().set("");
            else scrub(item.value());
          }
          std::string name = object["name"] | "";
          if (name == "token" || name == "password" || name == "noise_psk") {
            object.remove("default");
            if (object["description"].is<JsonObject>()) object["description"].as<JsonObject>().remove("suggested_value");
          }
        } else if (value.is<JsonArray>()) for (JsonVariant item : value.as<JsonArray>()) scrub(item);
      };
      scrub(document.as<JsonVariant>());
      result.clear(); serializeJson(document, result);
    }
  }
  {
    std::lock_guard<std::mutex> guard(owner->mutex_);
    owner->job_.status = status; owner->job_.body = std::move(result); owner->job_.busy = false; owner->job_.finished = millis();
  }
  delete job;
  vTaskDelete(nullptr);
}

void KsichtWeb::websocket_event_(void *argument, esp_event_base_t, int32_t id, void *event) {
  auto *exchange = static_cast<WsExchange *>(argument);
  if (exchange->finished) return;
  auto finish = [&](int status, const std::string &result) {
    exchange->status = status; exchange->result = result; exchange->finished = true; xSemaphoreGive(exchange->done);
  };
  if (id == WEBSOCKET_EVENT_ERROR || id == WEBSOCKET_EVENT_DISCONNECTED) {
    finish(503, "{\"error\":\"ha_websocket_disconnected\"}"); return;
  }
  if (id != WEBSOCKET_EVENT_DATA) return;
  auto *data = static_cast<esp_websocket_event_data_t *>(event);
  if (data->op_code != 1 && data->op_code != 0) return;
  if (data->op_code == 1 && data->payload_offset == 0) exchange->incoming.clear();
  if (exchange->incoming.size() + data->data_len > MAX_PROXY_BODY) { finish(503, "{\"error\":\"ha_response_too_large\"}"); return; }
  exchange->incoming.append(data->data_ptr, data->data_len);
  if (!data->fin || data->payload_offset + data->data_len < data->payload_len) return;
  json::parse_json(exchange->incoming, [&](JsonObject message) {
    std::string type = message["type"] | "";
    if (type == "auth_required") {
      auto auth = build_json([&](JsonObject root) { root["type"] = "auth"; root["access_token"] = exchange->request->token; });
      esp_websocket_client_send_text(exchange->client, auth.c_str(), auth.size(), pdMS_TO_TICKS(3000));
    } else if (type == "auth_invalid") finish(401, "{\"error\":\"ha_invalid_auth\"}");
    else if (type == "auth_ok") {
      auto &body = exchange->request->body;
      esp_websocket_client_send_text(exchange->client, body.c_str(), body.size(), pdMS_TO_TICKS(3000));
    } else if (type == "result" && message["id"] == 1) {
      std::string result;
      if (message["success"] == true) serializeJson(message["result"], result);
      else result = build_json([&](JsonObject root) { root["error"] = message["error"]["message"] | "ha_request_failed"; });
      finish(message["success"] == true ? 200 : 400, result);
    }
    return true;
  });
}

void KsichtWeb::websocket_request_(ProxyRequest *job, int &status, std::string &result) {
  esp_websocket_client_config_t config{};
  config.uri = job->url.c_str(); config.disable_auto_reconnect = true;
  config.task_stack = 8192; config.buffer_size = 2048; config.network_timeout_ms = 5000;
  if (job->ca.empty()) config.crt_bundle_attach = esp_crt_bundle_attach;
  else config.cert_pem = job->ca.c_str();
  auto client = esp_websocket_client_init(&config);
  if (!client) return;
  WsExchange exchange{job, client, xSemaphoreCreateBinary(), "", ""};
  exchange.incoming.reserve(MAX_PROXY_BODY);
  if (exchange.done) {
    esp_websocket_register_events(client, WEBSOCKET_EVENT_ANY, websocket_event_, &exchange);
    if (esp_websocket_client_start(client) == ESP_OK && xSemaphoreTake(exchange.done, pdMS_TO_TICKS(18000))) {
      status = exchange.status; result = std::move(exchange.result);
    }
    esp_websocket_client_stop(client);
    vSemaphoreDelete(exchange.done);
  }
  esp_websocket_client_destroy(client);
}
}  // namespace esphome::ksicht_web
