// GyverLamp2 HA extension 0.2.3. Original EEPROM structures are unchanged.
// Keep the two old rendering hooks so a 0.2.2 patched sketch can be upgraded
// by replacing only these extension tabs. Weather and text are retired.
static uint32_t haOffStart = 0;
static uint32_t haOffDuration = 0;
static uint32_t haLastTick = 0;
static uint64_t haUptimeMs = 0;

bool haDrawMessage() { return false; }
void haDrawWeather() {}

void haTick() {
  uint32_t nowMs = millis();
  haUptimeMs += (uint32_t)(nowMs - haLastTick);
  haLastTick = nowMs;
  if (!haOffDuration) return;
  if (!cfg.state) { haOffDuration = 0; return; }
  if ((uint32_t)(nowMs - haOffStart) >= haOffDuration) {
    haOffDuration = 0;
    turnoffTmr.stop(); dawnTmr.stop(); postDawn.stop();
    cfg.manualOff = 1;
    setPower(false);
    EE_updateCfg();
  }
}

uint32_t haTimerRemaining() {
  if (!haOffDuration) return 0;
  uint32_t elapsed = millis() - haOffStart;
  if (elapsed >= haOffDuration) return 0;
  return (haOffDuration - elapsed + 59999UL) / 60000UL;
}

void haSendState() {
  haTick();
  if (cfg.presetAmount < 1 || cfg.presetAmount > MAX_PRESETS ||
      cfg.curPreset < 0 || cfg.curPreset >= cfg.presetAmount) return;
  char reply[96];
  // Retain protocol v1 and its reserved temperature field for old HA clients.
  snprintf(reply, sizeof(reply), "GL_HA,1,%d,%d,%d,%d,%d,%d,%d,%d,999",
    (int)(cfg.state || dawnTmr.running() || postDawn.running()),
    (int)cfg.curPreset+1, (int)cfg.presetAmount, (int)cfg.bright,
    (int)CUR_PRES.speed, (int)CUR_PRES.scale, (int)CUR_PRES.color,
    (int)!!cfg.rotation);
  sendUDP(reply);
  if (cfg.WiFimode && WiFi.getMode() == WIFI_STA && WiFi.status() == WL_CONNECTED) {
    snprintf(reply, sizeof(reply), "GL_DIAG,1,0.2.3,%ld,%lu,%d,%d,%lu",
      (long)WiFi.RSSI(), (unsigned long)(haUptimeMs / 1000ULL),
      (int)cfg.curPreset+1, (int)CUR_PRES.effect, (unsigned long)haTimerRemaining());
    sendUDP(reply);
  }
}

// Explicit restart flushes the same EEPROM layout before resetting.
// Normal parameter changes use the upstream delayed-save mechanism.
bool haSaveBeforeRestart() {
  EEPROM.put(1, cfg);
  EEPROM.put(sizeof(cfg) + 1, dawn);
  EEPROM.put(sizeof(cfg) + sizeof(dawn) + 1, pal);
  EEPROM.put(sizeof(cfg) + sizeof(dawn) + sizeof(pal) + 1, preset);
  return EEPROM.commit();
}

bool haHandlePacket(const char *packet) {
  if (strncmp(packet, "GL_HAC,", 7)) return false;
  if (millis() - udpTmr < 500) return true;
  if (cfg.presetAmount < 1 || cfg.presetAmount > MAX_PRESETS ||
      cfg.curPreset < 0 || cfg.curPreset >= cfg.presetAmount) return true;
  const char *comma = strchr(packet+7, ',');
  if (!comma || comma == packet+7 || comma-packet-7 >= 20) return true;
  char command[20];
  size_t len = comma-packet-7;
  memcpy(command, packet+7, len); command[len] = 0;
  const char *arg = comma+1;
  // Retired commands are consumed, never interpreted as stock commands.
  if (!strcmp(command,"text") || !strcmp(command,"temperature")) return true;
  size_t n = strlen(arg);
  if (n<1 || n>5) return true;
  for (size_t i=0; i<n; ++i) if (arg[i]<'0' || arg[i]>'9') return true;
  long value = atol(arg);
  if (!strcmp(command,"timer")) {
    if (value>1440 || (value && !cfg.state)) return true;
    haOffStart = millis();
    haOffDuration = (uint32_t)value * 60000UL;
  } else if (!strcmp(command,"restart")) {
    if (value!=1) return true;
    udpTmr = millis();
    if (haSaveBeforeRestart()) { delay(100); ESP.restart(); }
    return true;
  } else if (!strcmp(command,"power")) {
    if (value>1) return true;
    udpTmr = millis();
    turnoffTmr.stop(); dawnTmr.stop(); postDawn.stop();
    cfg.manualOff = !value;
    if (!value) haOffDuration = 0;
    setPower(value);
    EE_updateCfg();
  } else if (!strcmp(command,"preset")) {
    if (value<1 || value>cfg.presetAmount) return true;
    if (cfg.curPreset != value-1) {
      setPreset(value-1); EE_updateCfg(); loading=true;
    }
  } else if (!strcmp(command,"brightness")) {
    if (value<1 || value>255) return true;
    if (cfg.bright != value) { cfg.bright=value; EE_updateCfg(); }
  } else if (!strcmp(command,"rotation")) {
    if (value>1) return true;
    if (cfg.rotation != value) { cfg.rotation=value; EE_updateCfg(); }
  } else if (!strcmp(command,"color")) {
    if (value>65535 || CUR_PRES.effect != 2) return true;
    byte hue = (byte)(value >> 8), saturation = (byte)(value & 255);
    if (CUR_PRES.color != hue || CUR_PRES.scale != saturation) {
      CUR_PRES.color=hue; CUR_PRES.scale=saturation; EE_updatePreset(); loading=true;
    }
  } else {
    if (value>255) return true;
    if (!strcmp(command,"speed")) {
      if (CUR_PRES.speed == value) return true;
      CUR_PRES.speed=value;
    } else if (!strcmp(command,"scale")) {
      if (CUR_PRES.scale == value) return true;
      CUR_PRES.scale=value;
    } else if (!strcmp(command,"hue")) {
      if (CUR_PRES.color == value) return true;
      CUR_PRES.color=value;
    } else return true;
    EE_updatePreset(); loading=true;
  }
  udpTmr=millis();
  return true;
}
