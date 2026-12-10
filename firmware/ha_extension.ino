// GyverLamp2 HA extension 0.3.0. Original EEPROM structures are unchanged.
// Keep the two old rendering hooks so a 0.2.2 patched sketch can be upgraded
// by replacing only these extension tabs. Weather and text are retired.
static uint32_t haOffStart = 0;
static uint32_t haOffDuration = 0;
static uint32_t haLastTick = 0;
static uint64_t haUptimeMs = 0;

// Visual alerts are a volatile rendering overlay, never an EEPROM preset.
static byte haAlertProfile = 0, haAlertEffect = 0, haAlertBrightness = 204;
static byte haAlertRate = 10, haAlertPreset = 1;
static uint32_t haAlertRGB = 0xFF0000UL, haAlertStartMs = 0, haAlertDurationMs = 0;
static uint32_t haAlertToken = 0;

// The stock renderer is shared only after its power/timer handling.
void haRenderEffect(int thisLength, byte thisScale, byte thisBright);

void haStopAlert() {
  if (!haAlertProfile) return;
  haAlertProfile = 0;
  loading = true;
  FastLED.clear();
  if (!cfg.state) FastLED.show();
}

bool haAlertIsActive() {
  if (haAlertProfile && haAlertDurationMs &&
      (uint32_t)(millis() - haAlertStartMs) >= haAlertDurationMs) haStopAlert();
  return haAlertProfile != 0;
}

bool haConsumeAlertClick() {
  if (!haAlertIsActive()) return false;
  haStopAlert();
  return true;
}

bool haRenderAlert() {
  if (!haAlertIsActive()) return false;
  // Let the normal timers continue in wall-clock time without drawing them.
  if (dawnTmr.running() || postDawn.running()) {
    if (dawnTmr.isReady()) {
      dawnTmr.stop(); postDawn.setInterval(dawn.post * 60000UL); postDawn.restart();
    }
    if (postDawn.isReady()) postDawn.stop();
  } else if (cfg.state && turnoffTmr.isReady()) {
    turnoffTmr.stop(); setPower(false);
  }
  if (haAlertEffect == 4) {
    if (haAlertPreset < 1 || haAlertPreset > cfg.presetAmount || haAlertPreset > MAX_PRESETS) {
      haStopAlert();
      return false;
    }
    // Only the synchronous effect-render call sees this temporary index.
    // No parsing, EEPROM writes, preset rotation, or power commands run here.
    int8_t normalPreset = cfg.curPreset;
    cfg.curPreset = haAlertPreset - 1;
    FastLED.setBrightness(haAlertBrightness);
    haRenderEffect(cfg.length, CUR_PRES.scale, haAlertBrightness);
    cfg.curPreset = normalPreset;
    return true;
  }
  uint32_t period = 10000UL / haAlertRate;
  uint32_t phase = (uint32_t)(millis() - haAlertStartMs) % period;
  byte intensity = 255;
  if (haAlertEffect == 0) intensity = phase < period / 2 ? 255 : 0;
  else if (haAlertEffect == 1) {
    uint32_t triangle = phase * 510UL / period;
    intensity = triangle <= 255 ? triangle : 510 - triangle;
  } else if (haAlertEffect == 3) {
    // At most two flashes per second, separated by at least 500 ms.
    intensity = (phase < 150 || (phase >= 500 && phase < 650)) ? 255 : 0;
  }
  CRGB color((byte)(haAlertRGB >> 16), (byte)(haAlertRGB >> 8), (byte)haAlertRGB);
  FastLED.setBrightness((uint16_t)haAlertBrightness * intensity / 255);
  FastLED.clear();
  uint32_t count = (uint32_t)cfg.length * cfg.width;
  if (count > MAX_LEDS) count = MAX_LEDS;
  fill_solid(leds, count, color);
  FastLED.show();  // retain stock FastLED current limit
  return true;
}

// Strict bounded decimal list parser; never pass alert packets to stock strtok.
bool haParseAlertFields(const char *p, uint32_t *values, byte &count) {
  count = 0;
  while (*p) {
    if (count >= 10 || *p < '0' || *p > '9') return false;
    uint32_t value = 0;
    do {
      byte digit = *p++ - '0';
      if (value > (2147483647UL - digit) / 10UL) return false;
      value = value * 10UL + digit;
    } while (*p >= '0' && *p <= '9');
    values[count++] = value;
    if (!*p) return true;
    if (*p++ != ',' || !*p) return false;
  }
  return false;
}

bool haHandleAlert(const char *packet) {
  if (strncmp(packet, "GL_ALERTC,", 10)) return false;
  if (millis() - udpTmr < 500) return true;
  uint32_t v[10];
  byte n;
  if (!haParseAlertFields(packet + 10, v, n) || n < 4 || v[0] != 1 ||
      v[2] < 1 || v[2] > 5) return true;
  if (v[1] == 0 && n == 4 && v[3] > 0) {
    if (v[3] == haAlertToken) return true;
    if (haAlertProfile == v[2]) haStopAlert();
    haAlertToken = v[3];
    udpTmr = millis();
    return true;
  }
  if (v[1] != 1 || n != 10 || v[3] > 4 || v[4] > 0xFFFFFFUL ||
      v[5] < 1 || v[5] > 255 || v[6] < 2 || v[6] > 20 ||
      v[7] > 600 || v[8] < 1 || v[8] > MAX_PRESETS || v[9] == 0 ||
      (v[3] == 3 && v[6] > 10) ||
      (v[3] == 4 && v[8] > cfg.presetAmount)) return true;
  // Retries of one command must not restart its countdown after a lost ACK.
  if (v[9] == haAlertToken) return true;
  haAlertProfile = v[2]; haAlertEffect = v[3]; haAlertRGB = v[4];
  haAlertBrightness = v[5]; haAlertRate = v[6];
  haAlertDurationMs = v[7] * 1000UL; haAlertPreset = v[8];
  haAlertToken = v[9]; haAlertStartMs = millis();
  FastLED.clear(); loading = true;
  udpTmr = millis();
  return true;
}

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
  haAlertIsActive();
  char alertReply[48];
  snprintf(alertReply, sizeof(alertReply), "GL_ALERT,1,%d,%lu",
           (int)haAlertProfile, (unsigned long)haAlertToken);
  sendUDP(alertReply);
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
    snprintf(reply, sizeof(reply), "GL_DIAG,1,0.3.0,%ld,%lu,%d,%d,%lu",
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
  if (haHandleAlert(packet)) return true;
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
