"""Parts and nets of the K-Line board with the ESP32-C3 SuperMini on it.

Used by gen_schematic.py and gen_pcb.py so the schematic and the PCB always match.
"""

FP = {
    "jst3": "Connector_JST:JST_XH_S3B-XH-A_1x03_P2.50mm_Horizontal",
    "sma": "Diode_SMD:D_SMA",
    "smb": "Diode_SMD:D_SMB",
    "sod123": "Diode_SMD:D_SOD-123",
    "ind": "Inductor_SMD:L_Changjiang_FXL0630",
    "cp100u": "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm",
    "cp470u": "Capacitor_SMD:CP_Elec_8x10",
    "c1206": "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder",
    "r1206": "Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder",
    "soic8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "c3": "kline:ESP32-C3-SuperMini",
    "buck": "kline:MP1584-Module",
    "hole": "MountingHole:MountingHole_3.2mm_M3",
}

# ref, lib_id, value, footprint, (x, y) on the schematic in mm, {pin number: net} (None = no connect)
PARTS = [
    ("J1", "Connector_Generic:Conn_01x03", "DLC (GND, K, +12V)", FP["jst3"], (30.48, 50.8),
     {"1": "GND", "2": "KLINE", "3": "+12V_IN"}),
    ("D1", "Device:D_Schottky", "SS34", FP["sma"], (76.2, 45.72), {"2": "+12V_IN", "1": "VBAT"}),
    ("D3", "Device:D_Zener", "SMBJ24A", FP["smb"], (99.06, 60.96), {"1": "VBAT", "2": "GND"}),
    ("L1", "Device:L", "22uH 1A", FP["ind"], (55.88, 81.28), {"1": "VBAT", "2": "VS"}),
    ("C1", "Device:C_Polarized", "100uF 35V", FP["cp100u"], (76.2, 81.28), {"1": "VS", "2": "GND"}),
    ("C2", "Device:C", "100nF", FP["c1206"], (96.52, 81.28), {"1": "VS", "2": "GND"}),
    ("U3", "kline:MP1584-Module", "MP1584 module", FP["buck"], (45.72, 114.3),
     {"1": "VS", "2": "GND", "3": "+5V_BUCK", "4": "GND"}),
    ("C3", "Device:C_Polarized", "470uF 16V", FP["cp470u"], (76.2, 114.3), {"1": "+5V_BUCK", "2": "GND"}),
    ("D5", "Device:D_Schottky", "SS34", FP["sma"], (96.52, 109.22), {"2": "+5V_BUCK", "1": "+5V"}),
    ("U1", "kline:L9637D", "L9637D", FP["soic8"], (147.32, 60.96),
     {"1": "RX", "2": None, "3": "+3V3", "4": "TX", "5": "GND", "6": "KLINE", "7": "VS", "8": "VS"}),
    ("C4", "Device:C", "100nF", FP["c1206"], (127.0, 88.9), {"1": "VS", "2": "GND"}),
    ("C5", "Device:C", "100nF", FP["c1206"], (142.24, 88.9), {"1": "+3V3", "2": "GND"}),
    ("D2", "Device:D", "1N4148W", FP["sod123"], (190.5, 45.72), {"2": "VS", "1": "KPU"}),
    ("R1", "Device:R", "1k 1/4W", FP["r1206"], (210.82, 45.72), {"1": "KPU", "2": "KLINE"}),
    ("D4", "Device:D_Zener", "SMBJ28A", FP["smb"], (210.82, 66.04), {"1": "KLINE", "2": "GND"}),
    ("U2", "kline:ESP32-C3-SuperMini", "ESP32-C3 SuperMini", FP["c3"], (170.18, 121.92),
     {"1": "+5V", "2": "GND", "3": "+3V3", "4": "TX", "5": "RX", "6": None, "7": None, "8": None,
      "9": None, "10": None, "11": None, "12": None, "13": None, "14": None, "15": None, "16": None}),
    ("#FLG01", "power:PWR_FLAG", "PWR_FLAG", "", (101.6, 142.24), {"1": "GND"}),
    ("#FLG02", "power:PWR_FLAG", "PWR_FLAG", "", (121.92, 142.24), {"1": "VS"}),
    ("#FLG03", "power:PWR_FLAG", "PWR_FLAG", "", (101.6, 165.1), {"1": "+3V3"}),
    ("#FLG04", "power:PWR_FLAG", "PWR_FLAG", "", (121.92, 165.1), {"1": "+12V_IN"}),
    ("H1", "Mechanical:MountingHole", "M3", FP["hole"], (241.3, 124.46), {}),
    ("H2", "Mechanical:MountingHole", "M3", FP["hole"], (261.62, 124.46), {}),
    ("H3", "Mechanical:MountingHole", "M3", FP["hole"], (241.3, 147.32), {}),
]

NOTES = [
    ((25.4, 30.48), "INPUT PROTECTION + FILTER\nDLC +12V is switched by the ignition key\nFuse 1A (automotive blade) in the +12V wire before J1"),
    ((25.4, 96.52), "5V SUPPLY: MP1584 module (set output to 5.0V before soldering)\nD5 blocks current between USB and the module"),
    ((121.92, 30.48), "K-LINE TRANSCEIVER (pinout checked: ST DS1765 Rev 7)\nL9637D: TX/RX non-inverting, firmware env c3_supermini\nVCC = 3.3V from the C3, LI tied to VS (L-line unused)"),
    ((134.62, 104.14), "ESP32-C3 SUPERMINI on 2x8 female headers\nTX = GPIO4, RX = GPIO3"),
]
