// Local browser OTA for the original GyverLamp2 ESP8266 project.
// Included only by apply_patch.py. The per-device credentials stay in a local header.
ESP8266HTTPUpdateServer haHttpUpdater;

void haWebOtaSetup() {
  // Reuse the stock EEPROM debounce timer; no layout changes.
  EEtmr.setInterval(15000UL);
  haHttpUpdater.setup(&server, "/update", HA_OTA_USERNAME, HA_OTA_PASSWORD);
  server.on("/", HTTP_GET, []() {
    if (!server.authenticate(HA_OTA_USERNAME, HA_OTA_PASSWORD)) {
      server.requestAuthentication();
      return;
    }
    String page = F("<!doctype html><meta charset='utf-8'><title>GyverLamp2 HA</title>"
                    "<h1>GyverLamp2 HA</h1><p>Extension 0.2.3 / original firmware 0.23b</p>"
                    "<p>Use a compiled ESP8266 sketch .bin only. Do not upload a filesystem image.</p>"
                    "<p>Free OTA space: ");
    page += String(ESP.getFreeSketchSpace());
    page += F(" bytes</p><p><a href='/update'>Update firmware</a></p>");
    server.send(200, "text/html; charset=utf-8", page);
  });
  // startup.ino already calls server.begin() on Wi-Fi connection and reconnect.
}

void haWebOtaLoop() {
  // Do not process OTA requests while the lamp is in its fallback AP mode.
  if (cfg.WiFimode && WiFi.getMode() == WIFI_STA && WiFi.status() == WL_CONNECTED) {
    server.handleClient();
  }
}
