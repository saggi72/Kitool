# Kết quả 5 mạch test — PCB Auto-Routing

**Engine:** Phase 1 Circuit Intelligence v0.7.0  
**KiCad:** 10.0.7  
**Tham số:** `--step 0.5 --time-limit 600`

| Board | Completion | Routed | DRC | Lỗi error | Via | PCB |
|---|---|---|---|---|---|---|
| ecc83 | 100.0% | 8/8 | PASS | 0 | 0 | `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\ecc83\auto_0\routed_board.kicad_pcb` |
| pic_programmer | 84.85% | 28/33 | INCOMPLETE | 0 | 5 | `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\pic_programmer\auto_0\routed_board.kicad_pcb` |
| sonde_xilinx | 80.0% | 20/25 | INCOMPLETE | 0 | 4 | `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\sonde_xilinx\auto_0\routed_board.kicad_pcb` |
| interf_u | 47.71% | 52/109 | FAIL | 2 | 16 | `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\interf_u\auto_0\routed_board.kicad_pcb` |
| stickhub | 2.38% | 1/42 | FAIL | 2 | 1 | `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\stickhub\auto_0\routed_board.kicad_pcb` |

## Chi tiết lỗi DRC mới theo board

- **ecc83**: không có lỗi mới
- **pic_programmer**: không có lỗi mới
- **sonde_xilinx**: không có lỗi mới
- **interf_u**: `starved_thermal/error: 2` — zone GND refill thiếu spoke cho pad GND
  (U3.1, JP1.15). Đây là hệ quả của việc thêm track: track mới chiếm chỗ, zone
  refill không đủ chỗ cho thermal relief. Không phải short hay clearance.
- **stickhub**: `copper_edge_clearance/error: 2` — track `Net-(J1-Pin_1)` đi ở
  x=157.2-157.3, chỉ cách mép phải board (158.3) 1.0-1.1 mm. Board chỉ rộng
  16.6 mm với 94 footprint; pad J1 nằm sát mép nên đường nối buộc phải đi gần mép.

## Hạn chế đã biết (ghi rõ, không che bằng waiver)

1. **starved_thermal trên interf_u**: zone refill sau khi thêm track có thể để
   pad GND thiếu spoke. Cần rip-up/reroute có tính đến thermal relief, hoặc để
   người dùng chỉnh zone.
2. **copper_edge_clearance trên stickhub**: board 16.6×40.1 mm với 94 footprint,
   pad sát mép. Grid router không có chỗ để giữ edge clearance cho mọi track.
3. **Completion thấp trên board đông**: interf_u 47.7%, stickhub 2.4%. Nguyên
   nhân là pad pair không có đường đi với clearance đúng, không phải time limit.
4. **Grid router đơn giản**: chưa có rip-up/reroute đầy đủ và negotiated
   congestion, nên board mật độ cao không đạt completion cao.

## Đường dẫn review

### ecc83

- Board chưa route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\ecc83\unrouted_board.kicad_pcb`
- PCB đã route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\ecc83\auto_0\routed_board.kicad_pcb`
- Báo cáo DRC: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\ecc83\auto_0`

### pic_programmer

- Board chưa route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\pic_programmer\unrouted_board.kicad_pcb`
- PCB đã route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\pic_programmer\auto_0\routed_board.kicad_pcb`
- Báo cáo DRC: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\pic_programmer\auto_0`

### sonde_xilinx

- Board chưa route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\sonde_xilinx\unrouted_board.kicad_pcb`
- PCB đã route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\sonde_xilinx\auto_0\routed_board.kicad_pcb`
- Báo cáo DRC: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\sonde_xilinx\auto_0`

### interf_u

- Board chưa route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\interf_u\unrouted_board.kicad_pcb`
- PCB đã route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\interf_u\auto_0\routed_board.kicad_pcb`
- Báo cáo DRC: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\interf_u\auto_0`

### stickhub

- Board chưa route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\stickhub\unrouted_board.kicad_pcb`
- PCB đã route: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\stickhub\auto_0\routed_board.kicad_pcb`
- Báo cáo DRC: `C:\Users\sangnm5\PycharmProjects\phase1_circuit_intelligence\demo_projects\stickhub\auto_0`
