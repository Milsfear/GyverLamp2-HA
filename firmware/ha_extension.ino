// Optional GyverLamp2 HA protocol extension v1. Install only with apply_patch.py.
// This file is new code; the upstream sketch is not redistributed.
static int haTemperature = 999;
static char haMessage[49] = "";
static uint32_t haMessageStart = 0;

// 3x5 glyphs, rows encoded as three bits (A-Z, 0-9, punctuation).
static const char haAlphabet[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .:+!?/_-";
static const uint8_t haGlyphs[][5] = {
  {2,5,7,5,5},{6,5,6,5,6},{3,4,4,4,3},{6,5,5,5,6},{7,4,6,4,7},
  {7,4,6,4,4},{3,4,5,5,3},{5,5,7,5,5},{7,2,2,2,7},{1,1,1,5,2},
  {5,5,6,5,5},{4,4,4,4,7},{5,7,7,5,5},{5,7,7,7,5},{2,5,5,5,2},
  {6,5,6,4,4},{2,5,5,7,3},{6,5,6,5,5},{3,4,2,1,6},{7,2,2,2,2},
  {5,5,5,5,7},{5,5,5,5,2},{5,5,7,7,5},{5,5,2,5,5},{5,5,2,2,2},{7,1,2,4,7},
  {7,5,5,5,7},{2,6,2,2,7},{6,1,7,4,7},{6,1,3,1,6},{5,5,7,1,1},
  {7,4,6,1,6},{3,4,7,5,7},{7,1,2,2,2},{7,5,7,5,7},{7,5,7,1,6},
  {0,0,0,0,0},{0,0,0,0,2},{0,2,0,2,0},{0,2,7,2,0},{2,2,2,0,2},
  {6,1,2,0,2},{1,1,2,4,4},{0,0,0,0,7},{0,0,7,0,0}
};

void haDrawText(const char *text, int x, CRGB color) {
  int y = (cfg.length - 5) / 2;
  for (size_t i = 0; text[i]; ++i) {
    const char *glyph = strchr(haAlphabet, text[i]);
    if (!glyph) continue;
    for (int row = 0; row < 5; ++row)
      for (int col = 0; col < 3; ++col)
        if (haGlyphs[glyph-haAlphabet][row] & (4 >> col))
          setPix(x + (int)i*4 + col, y + 4-row, color);
  }
}

bool haDrawMessage() {
  if (!haMessage[0] || cfg.deviceType == GL_TYPE_STRIP) return false;
  uint32_t offset = (millis() - haMessageStart) / 130;
  if (offset >= (uint32_t)(cfg.width + strlen(haMessage)*4)) {
    haMessage[0] = 0;
    return false;
  }
  FastLED.clear();
  haDrawText(haMessage, cfg.width - (int)offset, CRGB::White);
  return true;
}

void haDrawWeather() {
  if (cfg.deviceType == GL_TYPE_STRIP) return;
  char text[12];
  if (haTemperature == 999) strcpy(text, "-- C");
  else snprintf(text, sizeof(text), "%d C", haTemperature);
  FastLED.clear();
  int width = (int)strlen(text)*4 - 1;
  int x = (cfg.width-width)/2;
  if (width > cfg.width) x = cfg.width - (int)((millis()/180) % (cfg.width+width));
  haDrawText(text, x, CRGB::White);
}

void haSendState() {
  if (cfg.presetAmount < 1 || cfg.presetAmount > MAX_PRESETS ||
      cfg.curPreset < 0 || cfg.curPreset >= cfg.presetAmount) return;
  char reply[96];
  snprintf(reply, sizeof(reply), "GL_HA,1,%d,%d,%d,%d,%d,%d,%d,%d,%d",
    (int)(cfg.state || dawnTmr.running() || postDawn.running()),
    (int)cfg.curPreset+1, (int)cfg.presetAmount, (int)cfg.bright,
    (int)CUR_PRES.speed, (int)CUR_PRES.scale, (int)CUR_PRES.color,
    (int)!!cfg.rotation, haTemperature);
  sendUDP(reply);
}

bool haHandlePacket(const char *packet) {
  if (strncmp(packet, "GL_HAC,", 7)) return false;
  // Consume our namespace even for invalid or rate-limited packets.
  if (millis() - udpTmr < 500) return true;
  if (cfg.presetAmount < 1 || cfg.presetAmount > MAX_PRESETS ||
      cfg.curPreset < 0 || cfg.curPreset >= cfg.presetAmount) return true;
  const char *comma = strchr(packet+7, ',');
  if (!comma || comma == packet+7 || comma-packet-7 >= 20) return true;
  char command[20];
  size_t len = comma-packet-7;
  memcpy(command, packet+7, len); command[len] = 0;
  const char *arg = comma+1;
  if (!strcmp(command,"text")) {
    size_t n = strlen(arg);
    if (!cfg.state || cfg.deviceType == GL_TYPE_STRIP || n<1 || n>48) return true;
    for (size_t i=0; i<n; ++i) if (!strchr(haAlphabet,arg[i])) return true;
    strcpy(haMessage,arg); haMessageStart = millis(); udpTmr = millis();
    return true;
  }
  // Strict decimal with bounded length; reject trailing characters and overflow.
  size_t n = strlen(arg);
  if (n<1 || n>4) return true;
  for (size_t i=0; i<n; ++i) if (!(arg[i]>='0' && arg[i]<='9') && !(i==0 && n>1 && arg[i]=='-')) return true;
  int value = atoi(arg);
  if (!strcmp(command,"temperature")) {
    if (value < -80 || value > 80) return true;
    haTemperature = value;
  } else if (!strcmp(command,"power")) {
    if (value<0 || value>1) return true;
    udpTmr = millis();
    turnoffTmr.stop(); dawnTmr.stop(); postDawn.stop();
    cfg.manualOff = !value;
    if (!value) haMessage[0]=0;
    setPower(value); EE_updCfg();
  } else if (!strcmp(command,"preset")) {
    if (value<1 || value>cfg.presetAmount) return true;
    setPreset(value-1); EE_updCfg(); loading=true;
  } else if (!strcmp(command,"brightness")) {
    if (value<1 || value>255) return true;
    cfg.bright=value; EE_updCfg();
  } else if (!strcmp(command,"rotation")) {
    if (value<0 || value>1) return true;
    cfg.rotation=value; EE_updCfg();
  } else {
    if (value<0 || value>255) return true;
    if (!strcmp(command,"speed")) CUR_PRES.speed=value;
    else if (!strcmp(command,"scale")) CUR_PRES.scale=value;
    else if (!strcmp(command,"hue")) CUR_PRES.color=value;
    else return true;
    EE_updatePreset(); loading=true;
  }
  udpTmr=millis();
  return true;
}
