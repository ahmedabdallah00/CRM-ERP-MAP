/*
 * ESP32 Garment Factory Node — Wokwi ESP-IDF
 * Modified for Odoo industrial_rfid_tracking integration (Milestone 3)
 *
 * Wokwi project files in this folder:
 *   main.c          ← this file (copy into your Wokwi editor)
 *   odoo_http_snippet.c  ← reference only, logic is merged here
 *
 * Before running:
 *   1. Set ODOO_SCAN_URL to your Odoo instance (use ngrok if Odoo is local)
 *   2. Install industrial_rfid_tracking on Odoo
 *   3. Default reader MACHINE01 is created automatically on module install
 */

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "driver/i2c.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_crt_bundle.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "nvs_flash.h"

#define I2C_PORT I2C_NUM_0
#define OLED_ADDR 0x3C

#define OLED_SDA 21
#define OLED_SCL 22

#define OLED_WIDTH 128
#define OLED_HEIGHT 64
#define OLED_BUFFER_SIZE 1024

/* Wokwi built-in guest WiFi */
#define WIFI_SSID "Wokwi-GUEST"
#define WIFI_PASS ""

/* ── Odoo URL — pick ONE (uncomment the line you use) ───────────────
 *
 * LOCAL LAB + cloudflared (Wokwi live demo):
 *   1. Run: cloudflared tunnel --url http://localhost:8070
 *   2. Copy the https://xxxx.trycloudflare.com URL from terminal
 *   3. Paste below (must end with /api/rfid/scan)
 *
 * MANAGER SERVER (after module installed on 34.87.103.60):
 *   #define ODOO_SCAN_URL "http://34.87.103.60:8069/api/rfid/scan"
 */
#define ODOO_SCAN_URL "https://YOUR-TUNNEL.trycloudflare.com/api/rfid/scan"
#define ODOO_API_KEY "wokwi-dev-key-change-me"

#define FACTORY_ID "factory"
#define LINE_ID "line1"

#define WIFI_CONNECTED_BIT BIT0
#define WIFI_MAX_RETRY 15

static const char *TAG = "garment";
static EventGroupHandle_t wifi_event_group;
static int wifi_retry_count = 0;
static bool wifi_ready = false;
static char last_odoo_status[24] = "PENDING";

static uint8_t oled_buffer[OLED_BUFFER_SIZE];

typedef enum {
  MACHINE_IDLE,
  MACHINE_RUNNING,
  MACHINE_STOPPED
} machine_state_t;

static const char *machine_id = "MACHINE01";
static const char *operator_id = "NO-OP";
static machine_state_t machine_state = MACHINE_IDLE;
static int production_count = 0;

static const uint8_t font5x7[][5] = {
  {0x00,0x00,0x00,0x00,0x00},
  {0x00,0x00,0x5F,0x00,0x00},
  {0x00,0x07,0x00,0x07,0x00},
  {0x14,0x7F,0x14,0x7F,0x14},
  {0x24,0x2A,0x7F,0x2A,0x12},
  {0x23,0x13,0x08,0x64,0x62},
  {0x36,0x49,0x55,0x22,0x50},
  {0x00,0x05,0x03,0x00,0x00},
  {0x00,0x1C,0x22,0x41,0x00},
  {0x00,0x41,0x22,0x1C,0x00},
  {0x14,0x08,0x3E,0x08,0x14},
  {0x08,0x08,0x3E,0x08,0x08},
  {0x00,0x50,0x30,0x00,0x00},
  {0x08,0x08,0x08,0x08,0x08},
  {0x00,0x60,0x60,0x00,0x00},
  {0x20,0x10,0x08,0x04,0x02},
  {0x3E,0x51,0x49,0x45,0x3E},
  {0x00,0x42,0x7F,0x40,0x00},
  {0x42,0x61,0x51,0x49,0x46},
  {0x21,0x41,0x45,0x4B,0x31},
  {0x18,0x14,0x12,0x7F,0x10},
  {0x27,0x45,0x45,0x45,0x39},
  {0x3C,0x4A,0x49,0x49,0x30},
  {0x01,0x71,0x09,0x05,0x03},
  {0x36,0x49,0x49,0x49,0x36},
  {0x06,0x49,0x49,0x29,0x1E},
  {0x00,0x36,0x36,0x00,0x00},
  {0x00,0x56,0x36,0x00,0x00},
  {0x08,0x14,0x22,0x41,0x00},
  {0x14,0x14,0x14,0x14,0x14},
  {0x00,0x41,0x22,0x14,0x08},
  {0x02,0x01,0x51,0x09,0x06},
  {0x32,0x49,0x79,0x41,0x3E},
  {0x7E,0x11,0x11,0x11,0x7E},
  {0x7F,0x49,0x49,0x49,0x36},
  {0x3E,0x41,0x41,0x41,0x22},
  {0x7F,0x41,0x41,0x22,0x1C},
  {0x7F,0x49,0x49,0x49,0x41},
  {0x7F,0x09,0x09,0x09,0x01},
  {0x3E,0x41,0x49,0x49,0x7A},
  {0x7F,0x08,0x08,0x08,0x7F},
  {0x00,0x41,0x7F,0x41,0x00},
  {0x20,0x40,0x41,0x3F,0x01},
  {0x7F,0x08,0x14,0x22,0x41},
  {0x7F,0x40,0x40,0x40,0x40},
  {0x7F,0x02,0x0C,0x02,0x7F},
  {0x7F,0x04,0x08,0x10,0x7F},
  {0x3E,0x41,0x41,0x41,0x3E},
  {0x7F,0x09,0x09,0x09,0x06},
  {0x3E,0x41,0x51,0x21,0x5E},
  {0x7F,0x09,0x19,0x29,0x46},
  {0x46,0x49,0x49,0x49,0x31},
  {0x01,0x01,0x7F,0x01,0x01},
  {0x3F,0x40,0x40,0x40,0x3F},
  {0x1F,0x20,0x40,0x20,0x1F},
  {0x7F,0x20,0x18,0x20,0x7F},
  {0x63,0x14,0x08,0x14,0x63},
  {0x03,0x04,0x78,0x04,0x03},
  {0x61,0x51,0x49,0x45,0x43},
};

static const char *state_text(machine_state_t state) {
  if (state == MACHINE_RUNNING) return "RUNNING";
  if (state == MACHINE_STOPPED) return "STOPPED";
  return "IDLE";
}

/* Map OLED event labels to Odoo event names (rfid.event._map_event_type) */
static const char *odoo_event_name(const char *ui_event) {
  if (strcmp(ui_event, "LOGIN") == 0) return "login";
  if (strcmp(ui_event, "START") == 0) return "start";
  if (strcmp(ui_event, "PROD") == 0) return "production";
  if (strcmp(ui_event, "STOP") == 0) return "stop";
  if (strcmp(ui_event, "RESET") == 0) return "reset";
  if (strcmp(ui_event, "BOOT") == 0) return "heartbeat";
  return "scan";
}

static void oled_cmd(uint8_t cmd) {
  uint8_t data[2] = {0x00, cmd};
  i2c_master_write_to_device(I2C_PORT, OLED_ADDR, data, 2, 100 / portTICK_PERIOD_MS);
}

static void oled_data(uint8_t *data, size_t len) {
  uint8_t temp[129];
  temp[0] = 0x40;

  while (len > 0) {
    size_t chunk = len > 128 ? 128 : len;
    memcpy(&temp[1], data, chunk);
    i2c_master_write_to_device(I2C_PORT, OLED_ADDR, temp, chunk + 1, 100 / portTICK_PERIOD_MS);
    data += chunk;
    len -= chunk;
  }
}

static void oled_init() {
  i2c_config_t conf = {
    .mode = I2C_MODE_MASTER,
    .sda_io_num = OLED_SDA,
    .scl_io_num = OLED_SCL,
    .sda_pullup_en = GPIO_PULLUP_ENABLE,
    .scl_pullup_en = GPIO_PULLUP_ENABLE,
    .master.clk_speed = 400000,
  };

  i2c_param_config(I2C_PORT, &conf);
  i2c_driver_install(I2C_PORT, conf.mode, 0, 0, 0);
  vTaskDelay(100 / portTICK_PERIOD_MS);

  oled_cmd(0xAE);
  oled_cmd(0x20); oled_cmd(0x00);
  oled_cmd(0xB0); oled_cmd(0xC8);
  oled_cmd(0x00); oled_cmd(0x10);
  oled_cmd(0x40);
  oled_cmd(0x81); oled_cmd(0xFF);
  oled_cmd(0xA1); oled_cmd(0xA6);
  oled_cmd(0xA8); oled_cmd(0x3F);
  oled_cmd(0xA4);
  oled_cmd(0xD3); oled_cmd(0x00);
  oled_cmd(0xD5); oled_cmd(0xF0);
  oled_cmd(0xD9); oled_cmd(0x22);
  oled_cmd(0xDA); oled_cmd(0x12);
  oled_cmd(0xDB); oled_cmd(0x20);
  oled_cmd(0x8D); oled_cmd(0x14);
  oled_cmd(0xAF);
}

static void oled_clear() {
  memset(oled_buffer, 0, OLED_BUFFER_SIZE);
}

static void oled_pixel(int x, int y, bool on) {
  if (x < 0 || x >= OLED_WIDTH || y < 0 || y >= OLED_HEIGHT) return;
  int index = x + (y / 8) * OLED_WIDTH;
  if (on) oled_buffer[index] |= (1 << (y % 8));
  else oled_buffer[index] &= ~(1 << (y % 8));
}

static void oled_char(int x, int y, char c) {
  if (c < 32 || c > 90) c = ' ';
  const uint8_t *bitmap = font5x7[c - 32];
  for (int col = 0; col < 5; col++) {
    for (int row = 0; row < 7; row++) {
      oled_pixel(x + col, y + row, bitmap[col] & (1 << row));
    }
  }
}

static void oled_text(int x, int y, const char *text) {
  while (*text) {
    oled_char(x, y, *text);
    x += 6;
    text++;
  }
}

static void oled_show() {
  for (int page = 0; page < 8; page++) {
    oled_cmd(0xB0 + page);
    oled_cmd(0x00);
    oled_cmd(0x10);
    oled_data(&oled_buffer[OLED_WIDTH * page], OLED_WIDTH);
  }
}

static void show_dashboard(const char *event_name) {
  char line[32];
  oled_clear();

  oled_text(0, 0, "GARMENT NODE");
  snprintf(line, sizeof(line), "MC:%s", machine_id);
  oled_text(0, 10, line);
  snprintf(line, sizeof(line), "OP:%s", operator_id);
  oled_text(0, 20, line);
  snprintf(line, sizeof(line), "ST:%s", state_text(machine_state));
  oled_text(0, 30, line);
  snprintf(line, sizeof(line), "COUNT:%d", production_count);
  oled_text(0, 40, line);
  snprintf(line, sizeof(line), "EV:%s", event_name);
  oled_text(0, 50, line);
  snprintf(line, sizeof(line), "ODOO:%s", last_odoo_status);
  oled_text(0, 58, line);
  oled_show();

  printf("[OLED] %s | operator=%s state=%s count=%d odoo=%s\n",
         event_name, operator_id, state_text(machine_state),
         production_count, last_odoo_status);
}

/* ── WiFi ─────────────────────────────────────────────────────────── */

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t id, void *data) {
  if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
    esp_wifi_connect();
  } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
    wifi_ready = false;
    if (wifi_retry_count < WIFI_MAX_RETRY) {
      esp_wifi_connect();
      wifi_retry_count++;
      ESP_LOGW(TAG, "WiFi retry %d", wifi_retry_count);
    }
  } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
    wifi_ready = true;
    wifi_retry_count = 0;
    ESP_LOGI(TAG, "WiFi connected");
    xEventGroupSetBits(wifi_event_group, WIFI_CONNECTED_BIT);
  }
}

static void wifi_init_sta() {
  wifi_event_group = xEventGroupCreate();

  ESP_ERROR_CHECK(esp_netif_init());
  ESP_ERROR_CHECK(esp_event_loop_create_default());
  esp_netif_create_default_wifi_sta();

  wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
  ESP_ERROR_CHECK(esp_wifi_init(&cfg));

  esp_event_handler_instance_t instance_any_id;
  esp_event_handler_instance_t instance_got_ip;
  ESP_ERROR_CHECK(esp_event_handler_instance_register(
      WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, &instance_any_id));
  ESP_ERROR_CHECK(esp_event_handler_instance_register(
      IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL, &instance_got_ip));

  wifi_config_t wifi_config = {0};
  strncpy((char *)wifi_config.sta.ssid, WIFI_SSID, sizeof(wifi_config.sta.ssid));
  strncpy((char *)wifi_config.sta.password, WIFI_PASS, sizeof(wifi_config.sta.password));
  wifi_config.sta.threshold.authmode = WIFI_AUTH_OPEN;

  ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
  ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
  ESP_ERROR_CHECK(esp_wifi_start());

  ESP_LOGI(TAG, "Connecting to %s...", WIFI_SSID);
  EventBits_t bits = xEventGroupWaitBits(
      wifi_event_group, WIFI_CONNECTED_BIT, pdFALSE, pdFALSE, pdMS_TO_TICKS(15000));
  if (!(bits & WIFI_CONNECTED_BIT)) {
    strlcpy(last_odoo_status, "WIFI-FAIL", sizeof(last_odoo_status));
    ESP_LOGE(TAG, "WiFi connection timeout");
  }
}

/* ── Odoo HTTP POST ───────────────────────────────────────────────── */

static esp_err_t post_event_to_odoo(const char *ui_event) {
  if (!wifi_ready) {
    strlcpy(last_odoo_status, "NO-WIFI", sizeof(last_odoo_status));
    ESP_LOGW(TAG, "Skip Odoo POST — WiFi not ready");
    return ESP_FAIL;
  }

  const char *event = odoo_event_name(ui_event);
  char body[480];
  snprintf(body, sizeof(body),
           "{"
           "\"machine_id\":\"%s\","
           "\"factory_id\":\"%s\","
           "\"line_id\":\"%s\","
           "\"event\":\"%s\","
           "\"operator_id\":\"%s\","
           "\"machine_state\":\"%s\","
           "\"production_count\":%d,"
           "\"source\":\"wokwi\","
           "\"timestamp_ms\":%lu"
           "}",
           machine_id, FACTORY_ID, LINE_ID, event, operator_id,
           state_text(machine_state), production_count,
           (unsigned long)xTaskGetTickCount());

  esp_http_client_config_t config = {
      .url = ODOO_SCAN_URL,
      .method = HTTP_METHOD_POST,
      .timeout_ms = 10000,
      .crt_bundle_attach = esp_crt_bundle_attach,
  };

  esp_http_client_handle_t client = esp_http_client_init(&config);
  esp_http_client_set_header(client, "Content-Type", "application/json");
  if (ODOO_API_KEY[0] != '\0') {
    esp_http_client_set_header(client, "X-API-Key", ODOO_API_KEY);
  }
  esp_http_client_set_post_field(client, body, strlen(body));

  esp_err_t err = esp_http_client_perform(client);
  int status = esp_http_client_get_status_code(client);

  if (err == ESP_OK && status >= 200 && status < 300) {
    snprintf(last_odoo_status, sizeof(last_odoo_status), "OK-%d", status);
    ESP_LOGI(TAG, "Odoo POST %s → HTTP %d", event, status);
  } else {
    snprintf(last_odoo_status, sizeof(last_odoo_status), "ERR-%d", status);
    ESP_LOGE(TAG, "Odoo POST %s failed err=%d status=%d", event, err, status);
  }

  esp_http_client_cleanup(client);
  return (err == ESP_OK && status >= 200 && status < 300) ? ESP_OK : ESP_FAIL;
}

/* ── Main ─────────────────────────────────────────────────────────── */

void app_main() {
  printf("ESP32 Garment Factory Node - Wokwi + Odoo\n");

  esp_err_t ret = nvs_flash_init();
  if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    ESP_ERROR_CHECK(nvs_flash_erase());
    ret = nvs_flash_init();
  }
  ESP_ERROR_CHECK(ret);

  oled_init();
  show_dashboard("BOOT");

  wifi_init_sta();
  post_event_to_odoo("BOOT");

  int step = 0;

  while (true) {
    step++;

    if (step == 2) {
      operator_id = "OP-001";
      show_dashboard("LOGIN");
      post_event_to_odoo("LOGIN");
    } else if (step == 4) {
      machine_state = MACHINE_RUNNING;
      show_dashboard("START");
      post_event_to_odoo("START");
    } else if (step >= 5 && step <= 10) {
      production_count++;
      show_dashboard("PROD");
      post_event_to_odoo("PROD");
    } else if (step == 12) {
      machine_state = MACHINE_STOPPED;
      show_dashboard("STOP");
      post_event_to_odoo("STOP");
    } else if (step == 15) {
      operator_id = "NO-OP";
      machine_state = MACHINE_IDLE;
      production_count = 0;
      step = 0;
      show_dashboard("RESET");
      post_event_to_odoo("RESET");
    }

    vTaskDelay(1000 / portTICK_PERIOD_MS);
  }
}
