# dashboard-round: đồng hồ tròn Air Blade 125

Đồng hồ cho màn tròn **2.1 inch 360×360, chip GC9B72**, chạy trên **ESP32-WROVER-E**. Dữ liệu nhận không dây qua **ESP-NOW** từ bộ đọc K-Line ([`kline-reader`](../kline-reader)).

![Đồng hồ tròn](../../docs/images/dashboard_round.png)

*Ảnh render trên máy tính bằng `tools/preview.cpp`, không phải ảnh chụp màn thật.*

## Tình trạng
- **Lỗi đã biết:** màn thật có các điểm màu rải rác, chủ yếu ở cung bướm ga và đầu các vạch RPM. Hạ SPI từ 40 MHz xuống 20 MHz không hết lỗi, nên chưa rõ nguyên nhân.
- **Chưa thử với dữ liệu thật:** màn mới chạy ở chế độ DEMO, chưa nhận gói ESP-NOW từ bộ đọc K-Line.

## Hiển thị
- **Vòng RPM ngoài cùng:** 0–10.000 vòng/phút. Màu đổi từ xanh sang vàng trên 6500, đỏ trên 8000.
- **Cung mảnh bên trong:** độ mở bướm ga.
- **Giữa màn:** tốc độ (km/h), bên dưới là số RPM.
- **Dưới cùng:** nhiệt độ máy và điện áp ắc quy. Ngưỡng cảnh báo giống dashboard CYD.
- **Nhãn trạng thái:**
  - **DEMO:** không nhận được gói nào trong 3 giây, màn chạy mô phỏng 20 giây.
  - **LIVE:** đang có dữ liệu thật.
  - **ECU:** có gói nhưng phía xe báo lỗi. Giữa màn hiện lý do: `NO K-LINE`, `ECU NO REPLY`, `RECONNECTING`, `CONNECTING`.

## Nối dây
| Chân màn | ESP32-WROVER-E |
|---|---|
| VCC | 3V3 (không dùng 5V) |
| GND | GND |
| SCL | GPIO18 |
| SDA | GPIO23 |
| CS | GPIO22 |
| DC | GPIO21 |
| RST | GPIO4 |
| BL | Điện trở 100Ω → GPIO27 |
| SDO, TE | Để trống |

Dùng dây ngắn. Nếu hình bị nhiễu, giảm `TFT_SPI_HZ` trong `platformio.ini` xuống `20000000`.

## Nạp firmware
```bash
./flash.sh
```
Thêm dòng `round=<mac>` vào `../boards.local`. Mạch này dùng cùng board WROVER với env `wrover_2n2222`, nên script không phân biệt được hai firmware này bằng MAC.

**Thư viện:** GFX Library for Arduino **1.5.6** (bản 1.6 trở lên cần Arduino core 3) và driver cộng đồng [Arduino_GC9B72](https://github.com/MaliosDark/Arduino_GC9B72), ghim theo commit.

## Xem giao diện trên máy tính
`src/ui.cpp` không phụ thuộc Arduino, nên có thể render trên máy tính mà không cần màn:
```bash
clang++ -std=c++17 -O2 tools/preview.cpp src/ui.cpp -o /tmp/preview && /tmp/preview /tmp
```
Lệnh này tạo các file ảnh PPM cho từng trạng thái.

## Lệnh serial (115200 baud)
`d`: bật/tắt chế độ demo. Mỗi 5 giây log in số khung hình/giây và số gói đã nhận.
