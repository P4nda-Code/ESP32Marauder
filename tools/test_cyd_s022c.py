from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CydS022cTests(unittest.TestCase):
    def test_board_uses_its_own_parallel_st7789_setup(self):
        setup = (ROOT / "User_Setup_cyd_s022c.h").read_text()
        self.assertIn("#define ST7789_DRIVER", setup)
        self.assertIn("#define ESP32_PARALLEL", setup)
        self.assertIn("#define TFT_PARALLEL_8_BIT", setup)
        for pin in (
            "TFT_D0 15", "TFT_D1 13", "TFT_D2 12", "TFT_D3 14",
            "TFT_D4 27", "TFT_D5 25", "TFT_D6 33", "TFT_D7 32",
        ):
            self.assertIn(pin, setup)

    def test_cst816s_reads_finger_count_then_coordinates(self):
        display = (ROOT / "esp32_marauder" / "Display.cpp").read_text()
        self.assertIn("Wire.write(0x01); // GestureID, FingerNum, X/Y coordinate registers", display)
        self.assertIn("Wire.requestFrom(static_cast<uint8_t>(0x15), static_cast<uint8_t>(6))", display)
        self.assertIn("const uint8_t gesture = Wire.read();", display)
        self.assertIn("const uint8_t fingers = Wire.read();", display)

    def test_cst_touch_path_is_not_gated_by_ili9341_lcd(self):
        display = (ROOT / "esp32_marauder" / "Display.cpp").read_text()
        self.assertIn(
            "// CST816-family controllers (including CST820) are independent of LCD driver.",
            display,
        )
        self.assertIn(
            "#if defined(HAS_ILI9341) || defined(HAS_CST816S)",
            display,
        )

    def test_capacitive_touch_still_builds_tft_button_implementation(self):
        patch = (ROOT / "tools" / "patch_tft_espi_s022c.py").read_text()
        self.assertIn('tft_source = root / "TFT_eSPI.cpp"', patch)
        self.assertIn('#include "Extensions/Button.cpp"', patch)
        self.assertIn("independent of resistive TOUCH_CS", patch)

    def test_s022c_is_a_distinct_ci_and_installer_target(self):
        configs = (ROOT / "esp32_marauder" / "configs.h").read_text()
        workflow = (ROOT / ".github" / "workflows" / "build_parallel.yml").read_text()
        registry = (ROOT / "installer" / "targets.json").read_text()
        self.assertIn("#define HAS_CST816S", configs)
        self.assertIn("#define HAS_SEPARATE_SD", configs)
        self.assertIn('flag: "MARAUDER_CYD_S022C"', workflow)
        self.assertIn('tft_repo: "justcallmekoko/TFT_eSPI"', workflow)
        self.assertIn('"buildFlag": "MARAUDER_CYD_S022C"', registry)


if __name__ == "__main__":
    unittest.main()
