// ESP32-2432S022C CYD: ST7789 240x320 over an 8-bit parallel bus.
// This board is NOT pin-compatible with the 2432S028 CYD profile.
#define USER_SETUP_ID 9022
#define ST7789_DRIVER
#define ESP32_PARALLEL // Required by this pinned TFT_eSPI fork to expose its ESP32 parallel-bus class members
#define TFT_PARALLEL_8_BIT

#define TFT_WIDTH  240
#define TFT_HEIGHT 320

#define TFT_CS   17
#define TFT_DC   16
#define TFT_RST  -1
#define TFT_WR    4
#define TFT_RD    2

#define TFT_D0 15
#define TFT_D1 13
#define TFT_D2 12
#define TFT_D3 14
#define TFT_D4 27
#define TFT_D5 25
#define TFT_D6 33
#define TFT_D7 32

#define LOAD_GLCD
#define LOAD_FONT2
#define LOAD_FONT4
#define LOAD_FONT6
#define LOAD_FONT7
#define LOAD_FONT8
#define LOAD_GFXFF
#define SMOOTH_FONT
