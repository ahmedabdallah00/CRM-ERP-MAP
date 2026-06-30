/*
 * Wokwi ESP-IDF — Odoo integration snippet (Milestone 3)
 *
 * Add to your Wokwi main.c after WiFi is connected.
 * Replace ODOO_URL with your Odoo instance (use ngrok if local).
 *
 * Required sdkconfig / CMakeLists component: esp_http_client
 */

#include "esp_http_client.h"
#include "cJSON.h"

#define ODOO_URL "https://YOUR-ODOO.odoo.com/api/rfid/scan"
#define FACTORY_ID "factory"
#define LINE_ID "line1"

static esp_err_t post_event_to_odoo(const char *event_name,
                                    const char *operator_id,
                                    machine_state_t state,
                                    int count) {
  cJSON *root = cJSON_CreateObject();
  cJSON_AddStringToObject(root, "machine_id", machine_id);
  cJSON_AddStringToObject(root, "factory_id", FACTORY_ID);
  cJSON_AddStringToObject(root, "line_id", LINE_ID);
  cJSON_AddStringToObject(root, "event", event_name);
  cJSON_AddStringToObject(root, "operator_id", operator_id);
  cJSON_AddStringToObject(root, "machine_state", state_text(state));
  cJSON_AddNumberToObject(root, "production_count", count);
  cJSON_AddStringToObject(root, "source", "wokwi");
  cJSON_AddNumberToObject(root, "timestamp_ms", (double)xTaskGetTickCount());

  char *body = cJSON_PrintUnformatted(root);

  esp_http_client_config_t config = {
      .url = ODOO_URL,
      .method = HTTP_METHOD_POST,
      .timeout_ms = 5000,
  };
  esp_http_client_handle_t client = esp_http_client_init(&config);
  esp_http_client_set_header(client, "Content-Type", "application/json");
  esp_http_client_set_post_field(client, body, strlen(body));

  esp_err_t err = esp_http_client_perform(client);
  int status = esp_http_client_get_status_code(client);

  printf("[ODOO] POST %s status=%d err=%d\n", event_name, status, err);

  esp_http_client_cleanup(client);
  free(body);
  cJSON_Delete(root);

  return (err == ESP_OK && status >= 200 && status < 300) ? ESP_OK : ESP_FAIL;
}

/*
 * Call from your simulation loop — maps to your existing show_dashboard() calls:
 *
 *   step == 2  → post_event_to_odoo("login",  operator_id, machine_state, production_count);
 *   step == 4  → post_event_to_odoo("start",  operator_id, machine_state, production_count);
 *   step 5-10  → post_event_to_odoo("production", operator_id, machine_state, production_count);
 *   step == 12 → post_event_to_odoo("stop",   operator_id, machine_state, production_count);
 *   step == 15 → post_event_to_odoo("reset",  operator_id, machine_state, production_count);
 *
 * Milestone 4: replace operator_id with MFRC522 tag UID when RFID is wired.
 */
