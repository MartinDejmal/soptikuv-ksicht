#pragma once
#include "esphome/core/component.h"
#include <esp_http_server.h>
#include "esphome/components/json/json_util.h"
#include <deque>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <vector>
#include <array>
#include <esp_websocket_client.h>
#include <freertos/semphr.h>

namespace esphome::ksicht_web {
struct Field {
  const char *key;
  char type;  // s string, b bool, n number
  const char *initial;
  float minimum;
  float maximum;
  bool secret;
  bool reboot;
};

class KsichtWeb : public Component {
 public:
  KsichtWeb();
  void set_initial(const std::string &key, const std::string &value) { values_[key] = value; }
  void set_asset(int index, const uint8_t *data, size_t size) { assets_[index] = {data, size}; }
  void setup() override;
  void loop() override;
  float get_setup_priority() const override { return 801.0f; }
  void start();
  std::string text(const std::string &key) const;
  float number(const std::string &key) const;
  bool flag(const std::string &key) const { return text(key) == "true"; }
  void remember(const std::string &key, const std::string &value);
  std::array<uint8_t, 32> api_psk() const;
  uint32_t revision() const { std::lock_guard<std::mutex> guard(mutex_); return revision_; }
  void set_apply_callback(std::function<void()> fn) { apply_ = std::move(fn); }
  void set_action_callback(std::function<void(const std::string &)> fn) { action_ = std::move(fn); }
  void set_status_callback(std::function<std::string()> fn) { status_ = std::move(fn); }

 protected:
  using Values = std::map<std::string, std::string>;
  struct Asset { const uint8_t *data{nullptr}; size_t size{0}; } assets_[3];
  struct ProxyJob { uint32_t id{0}; bool busy{false}; int status{0}; std::string body; uint32_t finished{0}; } job_;
  struct ProxyRequest { KsichtWeb *owner; uint32_t id; std::string url, token, ca, method, body, handler; };
  struct Flow { std::string handler, origin; uint32_t created; };
  struct WsExchange {
    ProxyRequest *request;
    esp_websocket_client_handle_t client;
    SemaphoreHandle_t done;
    std::string incoming, result;
    int status{503};
    bool finished{false};
  };
  std::map<std::string, Flow> flows_;
  std::map<std::string, std::string> entries_;
  httpd_handle_t server_{nullptr};
  mutable std::mutex mutex_;
  Values values_;
  uint32_t revision_{1};
  bool started_{false};
  bool apply_pending_{false};
  bool reboot_required_{false};
  uint32_t save_at_{0};
  uint32_t status_at_{0};
  std::string status_json_{"{}"};
  std::deque<std::string> actions_;
  std::function<void()> apply_;
  std::function<void(const std::string &)> action_;
  std::function<std::string()> status_;
  std::string serialize_(const Values &values, bool secrets, bool portable = false) const;
  bool persist_(const Values &values, uint32_t revision);
  std::string update_(JsonObject root, bool loading, bool &success);
  bool validate_(const Values &values, std::string &error) const;
  bool read_body_(httpd_req_t *request, std::string &body);
  void send_(httpd_req_t *request, int status, const std::string &body, const char *type = "application/json");
  void proxy_(httpd_req_t *request, JsonObject body, bool websocket = false);
  static esp_err_t http_handler_(httpd_req_t *request);
  void handle_http_(httpd_req_t *request);
  static void proxy_task_(void *argument);
  static void websocket_event_(void *argument, esp_event_base_t base, int32_t id, void *event);
  static void websocket_request_(ProxyRequest *job, int &status, std::string &result);
};
}  // namespace esphome::ksicht_web
