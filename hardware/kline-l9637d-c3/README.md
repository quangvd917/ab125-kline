# kline-l9637d-c3: mạch đọc K-Line có ESP32-C3 SuperMini trên mạch

Bản mới của [kline-l9637d](../kline-l9637d): C3 SuperMini cắm thẳng lên mạch qua rào cái, không còn giắc J2. PCB **một mặt**, kích thước **70 × 38 mm**, để tự làm. Firmware dùng env `c3_supermini` như cũ, không phải sửa.

<p align="center">
  <img src="../../docs/images/pcb_c3_render_top.png" width="48%" alt="Mặt linh kiện xuyên lỗ">
  <img src="../../docs/images/pcb_c3_render_bottom.png" width="48%" alt="Mặt đồng">
</p>

## Khác gì so với bản cũ
- **C3 SuperMini trên mạch:** GPIO4 nối chân TX của L9637D, GPIO3 nối chân RX. Hai hàng chân cách nhau 15,24 mm.
- **Bỏ JP1:** LI nối thẳng lên VS bằng đường đồng, đúng cấu hình đã chạy trên xe.
- **Thêm D5 (SS34)** giữa ngõ ra MP1584 và chân 5V của C3, để chặn dòng giữa nguồn USB và module. C3 nhận khoảng 4,6–4,8V.
- **Module MP1584 là một footprint liền** theo số đo thật: lỗ cách nhau 19 × 14 mm, mỗi cực 2 lỗ cách 2,54 mm. Mỗi cặp lỗ được nối bằng đồng trên mạch.
- **Vùng không có đồng** dưới ăng-ten của C3.
- **3 lỗ M3:** góc trên bên trái không còn chỗ vì có C3.

## File
| File | Nội dung |
|---|---|
| `kline_l9637d_c3.kicad_pro` | Mở bằng KiCad 10 |
| `kline_l9637d_c3_schematic.pdf` | Sơ đồ nguyên lý |
| `bom.csv` | Danh sách linh kiện |
| `fab/print_copper_B.Cu_1to1.pdf` | Bản in lớp đồng, tỉ lệ 1:1 |
| `fab/print_top_layout_1to1.pdf` | Bố trí linh kiện ở mặt trên, tỉ lệ 1:1 |
| `tools/` | Script tạo schematic và PCB |

**Chạy lại script sẽ ghi đè file KiCad**, kể cả những gì đã sửa tay. Nếu đã chỉnh trong KiCad, đừng chạy lại.

## Kết quả kiểm tra
- **ERC:** 0 lỗi.
- **DRC:** 0 lỗi, 0 chỗ chưa nối, 0 sai khác với schematic. Quy tắc khoảng cách tối thiểu là 0,4 mm.
- Còn các cảnh báo về chữ silkscreen và 2 footprint được chỉnh pad (J1, C1). Chúng không ảnh hưởng tới mạch đồng.

**Đã làm thử:** mạch tự làm theo bản này đã chạy thành công.

## Trước khi ăn mòn
1. **In `fab/print_top_layout_1to1.pdf` đúng tỉ lệ 100%**, không chọn "Fit to page". Khung mạch phải đo được đúng 70 × 38 mm.
2. **Đặt linh kiện thật lên bản in để so:** C3, MP1584, J1, C1. Sau đó so các linh kiện dán với `fab/print_copper_B.Cu_1to1.pdf`.
3. **Xem vị trí ăng-ten của C3.** Vị trí hàng chân theo chiều dài board và vị trí ăng-ten được ước lượng từ ảnh. Ăng-ten phải nằm trên vùng không có đồng.
4. **Kiểm tra chiều giắc J1.** Từ trên xuống ở mặt trên là +12V, K, GND, miệng giắc quay ra mép phải. Cách đặt này tương đương bo cũ xoay 180°, nên cáp cũ dự kiến cắm đúng. Vẫn phải đo lại trước khi cấp điện.

## Làm mạch
- **In lớp đồng:** không lật ngược (mirror) bản in. Chữ trên bản in trông ngược là đúng, vì sau khi là ủi và ăn mòn, chữ sẽ đọc xuôi khi nhìn từ mặt đồng.
- **Linh kiện dán** hàn ở mặt đồng, kể cả U1, C3 và các tụ, diode. **Linh kiện xuyên lỗ** cắm từ mặt trên: rào cái cho C3, module MP1584, C1, J1.
- **C3 cắm với cổng USB hướng ra mép trên.** Chỉ cần hai hàng rào 8 chân, các chân không dùng chỉ để giữ board.
- **MP1584 xoay 180°** so với hình mô tả: IN ở bên phải, OUT ở bên trái. Pad vuông là IN+. Chỉnh module ra **5,0V trước khi hàn**.
- **Cầu chì 1A** lắp trên dây 12V, ngoài mạch.

## Kiểm tra sau khi hàn
Làm theo phần đo trước khi cấp điện trong [docs/hardware.md](../../docs/hardware.md), với hai điểm khác:
- Chân 7–8 của U1 luôn nối nhau, vì LI nối thẳng lên VS.
- Đo thêm D5 ở thang diode, từ phía module sang phía chân 5V của C3: khoảng 0,2–0,4V.
