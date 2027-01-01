# Ghi chú kỹ thuật

> Cách dựng chi tiết của từng phần, cho người sửa đúng phần đó: bản vẽ, agent, từng loại công trình và bộ luật của nó, bộ
> chấm, render, và các bẫy đã gặp. Không cần đọc hết. Bản đồ mã nguồn: [ARCHITECTURE.md](../ARCHITECTURE.md).
> Đường dẫn trong file này tính từ `backend/`, trừ khi ghi khác.

## Bản vẽ

- Lượt 1 của lõi vẽ: mặt bằng mọi tầng (cắt ở cao độ mặc định của ifcopenshell.draw) và 4 mặt đứng.
- Mặt cắt A-A (y = const, nhìn về phía sau nhà) và B-B (x = const, nhìn sang phải) do `outputs/drawings/planes.py` chọn: một mặt đi dọc vế thang, cả hai tránh trục tường, dầm, cột. Đặt bằng "camera" (IfcAnnotation ObjectType `DRAWING`, thân là hộp kéo theo hướng nhìn) thêm vào bản sao IFC trong bộ nhớ, **mỗi mặt cắt một lượt** (xem bẫy ở mục 8).
- Mặt bằng: tô tường và cột, cánh cửa mở 90° và cung quét (vẽ lại từ bản thiết kế), tên và diện tích lọt lòng của phòng, chuỗi kích thước theo mép khối, ranh đất, ký hiệu mặt cắt. Mặt đứng, mặt cắt: bỏ nét dưới mặt sân, đường mặt đất, chuỗi kích thước cao độ, ký hiệu cốt.
- Tỉ lệ chuẩn 1:100 (1:200, 1:500 khi không vừa); hai hình một tờ phải thu nhỏ thì tách mỗi hình một tờ. Khổ A3 ngang, khung tên dọc bên phải có câu "cần kiến trúc sư và kỹ sư có chứng chỉ kiểm tra".
- Tờ chi tiết thang (quyết định 92), theo thứ tự đọc mã: `stair_groups.py` nối các cầu thang thành chồng, gom tầng có
  cùng cách chia bậc, gom chồng giống nhau, và tạo lượt vẽ `ct-<số>` (mặt cắt dọc qua vế 2, chỉ đưa vào lõi vẽ các cấu
  kiện chạm hộp nhìn nên một lượt mất 1–6 giây); `stair_plan.py` lấy tường, cửa từ mặt bằng tầng rồi vẽ bậc, lan can
  thẳng từ `StairLayout`; `stair_section.py` ghi cao độ, kích thước, khoảng thông thủy và vẽ chi tiết bậc;
  `stair_sheets.py` chọn hình; `sheet.pack` xếp các hình khác cỡ, mỗi hình một tỉ lệ (1:50; chi tiết 1:10, thu còn 1:20
  nếu nhờ vậy mà nằm chung tờ với mặt cắt).
  - Chồng thang cao quá 11,5 m thì cắt lược (`Squeeze`): bỏ đúng một số nguyên lần chiều cao tầng nên hai nửa vẫn khớp;
    cao độ ghi ra là cao độ thật.
  - Khoảng thông thủy đo từ mũi bậc vế 2 thẳng lên bê tông hoặc tường bị cắt gần nhất, tính trên nét của lõi vẽ chứ không
    từ công thức, nên có dầm chạy qua lòng thang thì số này nhỏ hẳn đi và thấy được ngay.
- DXF: mm thật 1:1 trong model space, mỗi tờ một hàng; lớp `CAT-<loại cấu kiện>`, `NHIN`, `TO-*` (hatch), `KICH-THUOC` (dimension thật), `CHU`, `CAO-DO`, `CUA-DI-MO`, `RANH-DAT`, `MAT-DAT`, `KY-HIEU`.

## Agent

```
lời mô tả ─► vòng lặp (loop.py) ─► Gemini (lời dặn + lịch sử + khai báo 8 công cụ)
                 ▲                       │ gọi công cụ
                 │                       ▼
                 └── kết quả công cụ ◄── tools.py: ghi_yeu_cau, viet_thiet_ke / sua_thiet_ke (lưu vNNN.json),
                                          dung_va_kiem_tra (IFC + bộ luật), render_va_cham (Blender + 1 lượt chấm ảnh),
                                          xem_thiet_ke, hoi_lai, hoan_tat (code kiểm đạt)
phiên: out/phien/<ngày-giờ>/  mo-ta.txt, vNNN.json, ifc/, xem/, nhat-ky.jsonl, state.json (lịch sử, vòng, lượt, kết thúc)
```

- Dừng khi: đạt, hỏi lại, bế tắc (cùng lỗi 3 vòng liền hoặc 3 lần liền không gọi công cụ), hết vòng (8) hoặc hết lượt (40), người dùng tạo file `dung`, ảnh không lên điểm (3 lần chấm liền không vượt mốc 0,3; đưa bản đạt luật có điểm cao nhất). Hết lượt ngày hoặc lỗi AI là **tạm dừng**: state.json đã lưu, `thiet-ke --tiep <phiên>` chạy tiếp từ đúng chỗ.
- Gemini 3 đòi gửi lại `thought_signature` của lời gọi công cụ: lịch sử lưu nguyên `Content` (model_dump_json) để chạy tiếp vẫn hợp lệ. Chỉ giữ ảnh của lượt chấm mới nhất trong lịch sử cho đỡ token.
- **Gói lịch sử:** chữ ký suy nghĩ chiếm phần lớn lịch sử (lần chạy thật đầu: ~60 nghìn token vào mỗi lượt gọi). Hết một vòng mà lịch sử dài quá 60 nghìn ký tự thì code thay cả lịch sử bằng một tin tóm tắt (lời mô tả, yêu cầu, số vòng, bản mới nhất đầy đủ, điểm ảnh các bản, kết quả công cụ vừa chạy, ảnh mới nhất). Tin của người dùng mở lượt mới nên chữ ký cũ không còn phải gửi.
- **Theo đúng số người dùng nêu:** phòng có `dt_yeu_cau_m2` (agent chép từ mô tả, không tự đổi; người dùng sửa được ở chế độ chuyên sâu). Luật `dien_tich_yeu_cau` so với diện tích lọt lòng: thiếu quá 15 % là cảnh báo, thừa quá 15 % là gợi ý. Lý do: lần chạy thật đầu (2026-12-10) agent thu phòng ngủ 15 m² còn 10,4 m² mà không báo; tiêu chí "khớp mô tả" của lượt chấm ảnh chỉ nhìn ngoài nhà.
- **Ảnh mốc** `backend/agent/reference_images/biet-thu-mau.jpg`: ảnh xem trước của căn mẫu đã duyệt, gửi kèm mỗi lần chấm và quy ước là 7/10. Tạo lại bằng `python scripts/make_reference_images.py`.
  Mỗi loại công trình có ảnh mốc riêng `reference_images/<loai>.jpg` (vd `truong_hoc.jpg`), tạo từ căn mẫu
  `designs/<loai>-mau.json` bằng `python scripts/make_reference_images.py --loai truong_hoc` sau khi chủ dự án duyệt render.
  `review_image.reference_image_for(loai)` chọn ảnh; loại chưa có ảnh riêng thì dùng ảnh biệt thự và state.json ghi chú lại.

## Loại công trình, tầng điển hình

- `loai_cong_trinh` (mặc định `nha_o`) chọn ảnh mốc và bộ luật. Mỗi luật ghi `loai` là tập loại công trình điều khoản
  viết cho (`None`: mọi loại); luật TCVN 13967, mật độ xây dựng, kết cấu sơ bộ BTCT có `loai=NHA_O`.
  Loại khác mang nhãn `UNCHECKED_LABEL` ("Chưa kiểm đủ quy chuẩn") ở màn kết quả, `bao-cao.md`, `kiem-tra.txt` và
  khung tên bản vẽ, kèm câu `rules.unchecked_note(loai, cap_hoc)` ("Đã kiểm: …. Chưa kiểm: …") từ `rules/coverage.py`: mỗi
  mục "đã kiểm" là một câu thường kèm tiền tố nguồn của các luật làm nên nó (`Muc`), riêng cho từng loại và cấp học.
  tests/rules/test_coverage.py đối chiếu hai chiều với luật đang chạy của từng loại: thêm luật mà quên sửa danh sách,
  hay danh sách nêu điều không có luật nào kiểm, thì test đỏ. Nhà ở không có nhãn.
- Phần chung của luật an toàn cháy (QCVN 06:2022/BXD) ở `rules/fire_safety.py`: nhóm F theo loại công trình (Bảng 6), số
  người theo hệ số không gian sàn (Bảng G.9; xưởng theo `so_cong_nhan`), chiều cao PCCC (mục 1.4.9: tới bậu cửa sổ
  cao nhất của tầng trên cùng, bỏ tum kỹ thuật; lan can ban công, hành lang hở, mái có vườn tính tới mép trên), và
  `EscapeGraph`: đồ thị thoát nạn một tầng (nút là cửa đi và điểm trên ranh hai phòng thông nhau; trong hành lang, sảnh,
  thang tầng 1 và các phòng `through`, nút nối thẳng với nhau). Lối ra: tầng 1 là cửa ra ngoài và cạnh hở của phòng hở;
  tầng khác là cửa vào buồng thang. `from_door` cho quãng tới lối ra gần nhất và cửa có nằm giữa hai lối ra không
  (hai lối ra mà bước đầu đi ngược hướng nhau); `farthest` cho điểm xa nhất trong phòng (Bảng G.2b, G.3).
  `BanThietKe.cap_hoc` (tiểu học, THCS, THPT) và `so_cong_nhan` chọn ngưỡng cho trường học và nhà xưởng.
  Sảnh chỉ tính người ở tầng 1 (sảnh đón khách); sảnh thang dưới hầm, ở tum là lối đi phụ trợ (chú thích G.3).
- Luật thoát nạn QCVN 06 ở `rules/egress_exits.py`, `egress_routes.py`, `fire_limits.py`, phần chung ở `egress_base.py` (10 luật, nhóm `quy_chuan`, không áp cho nhà ở; phần buồng thang
  ở `stairwells.py`):
  số lối ra của gian phòng (3.2.5) và của tầng (3.2.6, 3.2.7), lối ra phân tán (3.2.8), kích thước lối ra (3.2.9),
  hành lang (3.3.5, 3.3.6), vế thang (3.4.1–3.4.3), khoảng cách tới lối ra (Phụ lục G), chiều cao PCCC và diện tích
  tầng (Phụ lục H), buồng thang N1 khi cao trên 28 m (3.4.13, chỉ cảnh báo vì bản thiết kế không ghi loại buồng thang),
  thang tầng 1 ra ngoài không xuyên phòng (3.2.1a). Chùa chưa có nhóm F nên bỏ khoảng cách và chiều cao PCCC.
  Giả định chung: bậc chịu lửa I, cấp S0; nhà xưởng hạng C. Phòng thông nhau (`mo_thong`) gộp thành một gian; lối ra
  ở tầng 1 là cửa ra ngoài của phòng không phụ trợ và cạnh hở, ở tầng trên là cửa vào buồng thang.
- Luật QCVN 04 cho nhà chung cư ở `rules/apartments.py` (tập `APARTMENT_RULES`, 7 luật, nhóm `quy_chuan`, `loai={"chung_cu"}`):
  diện tích sử dụng căn hộ từ 25 m² (2.2.4.1; thông thủy cộng toàn bộ ban công giáp cạnh căn, mục 1.4.13), tỷ lệ căn
  dưới 45 m² (2.2.4.2, chỉ gợi ý vì không biết loại dự án), phòng ngủ từ 9 m² (2.2.4.4), chiều cao thông thủy theo loại
  phòng (2.2.10), cửa sổ cứu nạn 600 × 600 mm cho căn không có ban công (2.2.11), lan can 1,4 m (2.2.12: đọc
  `cao_m` của mọi `IfcRailing`, ban công và phòng hở trên tầng 1 không có lan can, tường chắn mái có vườn), số thang
  máy theo số tầng (mục 1.4.14: kể tum, không kể hầm) và 70 căn một thang (2.4.1, 2.4.2), thang máy chữa cháy khi cao
  PCCC trên 50 m hay hầm sâu quá 9 m (2.4.3, cảnh báo). Chung cư được dựng lan can 1,4 m
  (`assembler.RAILING_APARTMENT`; công trình công cộng khác 1,1 m, nhà ở theo gói phong cách).
- Luật trường học ở `rules/schools.py` (tập `SCHOOL_RULES`, 9 luật, `loai={"truong_hoc"}`, mức cảnh báo vì là
  tiêu chuẩn): số tầng (TCVN 8793 4.2.4: tiểu học quá 3 tầng; TCVN 8794 4.2.4: trung học quá 4 tầng); riêng tiểu học
  kiểm thêm TCVN 8793: phòng học ở tầng hầm (5.1.4), chiều cao thông thủy theo Bảng 1 (5.1.7), hành lang lọt lòng
  từ 2,1 m và lan can hành lang hở từ 1 m (5.1.8), cầu thang bậc ≤ 150 mm, mặt bậc ≥ 300 mm, dốc 22–24°, vế thang
  chính 1,8 / 2,1 m (trên 200 học sinh), vế phụ 1,2 m (5.1.9; thang rộng nhất tầng là thang chính), phòng học lấy
  sáng một phía rộng ≤ 7,2 m (5.2.2), diện tích 1,25 m²/học sinh với lớp 35 em (5.2.3, gợi ý), hai cửa từ 1 m (5.2.7,
  5.2.8). Chưa rõ cấp học (`cap_hoc` trống) thì không kiểm; THCS, THPT mới có mục 4.2.4 (chưa đọc được mục 5 của
  TCVN 8794). Trường tiểu học được dựng cầu thang bậc 150 mm dốc 23° (`stairs.PRIMARY_RISER`, `PRIMARY_SLOPE`).
- Luật nhà xưởng ở `rules/factories.py` (tập `FACTORY_RULES`, `loai={"nha_xuong"}`, cảnh báo): TCVN 4604 3.1.8 từ nền tới
  đáy kèo (hay chiều cao tầng) từ 3,6 m; 4.2.7 cửa trời dài không quá 84 m. Bộ dựng đặt cửa trời lùi vào một bước
  cột (hàng cột ngang đầu tiên) từ mỗi đầu hồi; không tìm được hàng cột thì lùi `MONITOR_INSET` (8 m, tối đa 1/6).
- Kết cấu sơ bộ cho công trình không phải nhà ở ở `rules/structural.py` (`FRAMED_BUILDINGS`). Luật nhà ở giữ
  nguyên; mỗi luật công trình là bản cho công trình của một luật nhà ở:
  `nhip_dam_cong_trinh` (dầm BTCT 9/12 m, thép đỡ sàn 12/18 m, gỗ 6/8 m: cảnh báo/lỗi), `o_san_cong_trinh` (cạnh ngắn
  6/9 m, sơ bộ sàn dày cạnh ngắn / 40), `cot_khong_do_cong_trinh` (cột đứng trên dầm sàn dưới → dầm chuyển, cảnh báo;
  ở tầng trên cùng như tum → gợi ý; không đứng trên dầm nào → lỗi), `dam_thap_thoat_nan` (QCVN 06 3.3.6, 2 m). Nguồn
  `so_bo_ket_cau_cong_trinh` (kinh nghiệm, chưa xác nhận). Chỉ xét dầm, sàn thật sự được dựng (`built_beams`: id có
  trong mô hình; `panel_slab`: tấm sàn phủ tâm ô), đáy dầm đo từ cấu kiện (`beam_bottom`, khung thép là tiết diện chữ I
  thật), phát hiện gom một dòng mỗi mức cho cả công trình. `cua_cat_dam` chạy cho mọi loại, bỏ cửa không có tường chủ
  (vách kính treo).
- `cua_trung_cot` (mọi loại, nguồn `nguyen_tac`): lỗ cửa chồng quá 1 cm theo chiều dài tường và theo cao độ lên cột nằm
  trong tường hoặc đứng cách mặt tường tới `COLUMN_REACH` (0,1 m, cột thép sát mặt trong tường). Xét cả cột BTCT khuất
  trong tường: ảnh phối cảnh không vẽ chúng (`lo_ra`) nhưng trong IFC cột xuyên qua cửa. Thông báo gợi ý `cach_m` gần
  nhất ở hai phía tránh được mọi cột và cửa khác trên cùng tường (làm tròn ra ngoài 5 cm), không có thì bảo thu hẹp
  cửa. `Context.wall_refs` tra được cả id từng lớp của tường nhiều lớp, và `_on_wall` lấy tầng theo cửa: cửa tầng lửng
  nhà xưởng khoét vào lớp tôn của tường tầng 1 cao suốt hai tầng.
- Căn mẫu cố tình sai: `designs/<loai>-mau-loi.json` sinh bằng `scripts/make_faulty_designs.py` từ căn mẫu đã
  duyệt cộng một lô thao tác `agent.tools.apply_ops` (mỗi lỗi một dòng `gia_dinh`). tests/rules/test_faulty_designs.py khóa
  đúng các phát hiện mới so với căn mẫu và kiểm file trên đĩa khớp script. Tên phòng, tầng đặt giữa câu thông báo đi
  qua `rules.base.lower_first` (chỉ viết thường chữ đầu: "phòng học A2", "WC nam"). Agent sửa được mọi mục của khuôn mẫu
  trừ `khuon` (`LIST_SECTIONS`, `VALUE_SECTIONS` có cả `cau_truc`, `cap_hoc`, `so_cong_nhan`; test khóa).
- Khung (`building/frame.py`) liên quan: `support_beams()` thêm dầm đỡ (`kind = "do"`) ở sàn ngay dưới khối bắt đầu
  từ tầng trên, theo tim tường các cạnh nằm trên sàn mà chưa có dầm, kéo tới dầm vuông góc gần nhất và chia nhịp ở mỗi
  dầm cắt qua; đánh số sau các dầm cũ cùng cao độ. `void(k, i)`: cao độ trong lòng khối thông tầng không có dầm lưới bên
  trong và ô sàn của khối đó (sàn lửng dùng khung riêng của khối thường chồng bên trong). `add_steel_frame()` xét dầm đỉnh
  tầng dưới mái tôn theo điểm giữa dầm (chỗ hai mái giáp nhau, đầu dầm nằm ngoài từng mái).
- Tầng điển hình: `Tang.giong_tang` trỏ tới tầng mẫu. Bản thiết kế lưu (và agent đọc, người dùng sửa) ở dạng gọn.
  `design.typical.expand(bt)` chép phòng, cửa, cột, ban công của tầng mẫu sang từng tầng giống nó, id bản sao là
  `<id gốc>~<id tầng>` (khuôn mẫu cấm `~` trong id, nên bản sao luôn nhận ra được). Ba chỗ nở: `Assembly.__init__`
  (nên IFC, khối lượng, bản vẽ thấy đủ tầng qua `asm.bt`), `rules.Context` và `design.consistency`.
  Không có tầng điển hình thì `expand` trả lại đúng đối tượng cũ: IFC giống từng byte.
- `typical.merge_copies` gộp phát hiện lặp lại ở các bản sao về mục gốc (tầng mẫu cũng có thì bỏ; chỉ bản sao có thì
  giữ một dòng, ghi "lặp lại ở tầng …"). Ở giao diện, bấm vào bản sao trong hình 3D (`P2-ngu~T5`) mở mục gốc ở tầng mẫu.
- Phòng hở (`Phong.ho`, quyết định 34): `walls.add_storey_walls` chia mỗi cạnh đường bao thành khoảng có tường và khoảng
  giáp phòng hở; tường bao chỉ dựng ở khoảng có tường (đầu giáp khoảng hở cắt vuông và kéo thêm nửa bề dày tường ngăn để
  che đầu tường ngăn). `asm.open_edges[tầng]` (theo phòng) và `asm.open_runs[tầng]` (đã gộp) ghi các đoạn không tường;
  `on_open_edge()` dùng cho: sơn cột, dầm khung lộ ra (vai trò `cot`, vật liệu IFC vẫn là bê tông), luật `cot_trong_phong`
  bỏ qua cột ở mép hở, luật `loi_di` nối phòng hở tầng 1 ra ngoài. Lan can phòng hở (`<phòng>-LC`, từ tầng 2) và lan can
  ban công dùng chung `railings.make_railing()` theo kiểu `con_tien | song_thep | tuong_lung`. `building/frame.py` chia thêm
  cột ở cạnh ngắn của khối khi phòng hở chạy dọc cạnh đó dài hơn 4,5 m.
- Tầng hầm (`Tang.ham`, quyết định 37): `bt.ground_index` là chỉ số tầng 1 thật, `bt.tang_1` là id của nó;
  `elevation()`/`top()` trừ chiều cao các tầng hầm. Mọi chỗ cần "tầng 1" (nền, bậc, lối vào, ban công tầng trệt, luật lối
  đi, mật độ) dùng hai thuộc tính này, không dùng `tang[0]`. Tường bao hầm vai trò `tuong_ham`; đáy hầm `NEN-<hầm>-k`
  dày `BASEMENT_SLAB`; nền tầng 1 chỉ phủ phần ngoài hầm (`difference_loops`). `building/frame.py`: cột tầng 1 ngoài hầm
  có móng riêng, móng dưới hầm nằm dưới đáy hầm.
- Móng của cột sát ranh đất lệch tâm vào trong (`frame.inside_lot`): mép móng trùng ranh, không sang đất bên cạnh.
- Kéo trên mặt bằng (quyết định 83, 94), ở `frontend/src/lib/design/`:
  - `buildingLines.ts` gom các mặt khối thẳng hàng và nối liền nhau thành một đường tường ngoài; `followers.ts` tìm thứ đi theo.
    Mục nằm ở góc trong, chạm hai tường, thì gắn với tường nó áp vào dài hơn; không có quy tắc này thì kéo tường này dính
    ban công của tường kia.
  - Khối có cầu trục (`buildingLines.craneCountsBays`): cầu trục đếm nhịp theo cạnh ngắn, nên cạnh ngắn phải vẫn là cạnh ngắn
    sau khi kéo.
  - Góc nhà cách mép cửa 0,27 m (`OUTER_GAP`), bằng bề dày tường ngoài cộng 5 cm, trùng `Assembly.find_wall`; để ít hơn thì cửa
    báo `khong_co_tuong`.
  - Khung nhìn (viewBox) phải tính theo bản đã lưu, không theo bản xem trước: tính cả bậc đang dời theo thì hình co lại trong lúc
    kéo và tường chạy xa hơn tay.
  - Mặt tường cách ranh đất 0,15 m (`TRIM`) vì phào tầng nhô ra tới 0,14 m; mái dốc cộng thêm độ vươn.
  - `backend/server/draft._avoid_columns` dời mọi cửa trúng cột một lượt rồi kiểm một lần (0,1–0,3 s mỗi lần kiểm); cửa nào chưa
    ổn thì bỏ ra. Chỉ chạy cho cửa có mã trong `keo`; sửa bằng số thì giữ đúng số người dùng gõ.
- Nút thêm, nhân bản khối, hầm, dốc xe, cầu trục (quyết định 95), ở `frontend/src/lib/design/`:
  - Mỗi nút trả về một lô thao tác (`ops.EditBatch`, mã mới không trùng cả mã vừa xoá trong lô), câu báo và `movable`: các cửa máy
    chủ được dời khi trúng cột. Có nhiều cách thì trả `choices`, `ItemActions.tsx` hỏi.
  - `addBlock.findSpot` chấm điểm từng chỗ đặt: rộng thì cộng; che cửa sổ, lệch hàng cột, chắn lối ra thì trừ. Khối thấp hơn nhà
    tránh áp vào buồng thang: tường trệt ở đó thành tường trong, mỏng hơn tường ngoài tầng trên, lòng thang rộng ra và vế thang
    thành rộng hơn chiếu tới.
  - `copyBlock.ts` nhân bản khối cùng mọi thứ trong nó; xưởng thì không chép văn phòng bên trong, chỗ đó thành nền xưởng.
    Chỗ đặt là một `Placement` (`placement.ts`): dời hoặc soi gương dọc một trục, mọi thứ có hướng (cạnh cửa, lan can, hướng
    bậc, gian nhà, nhịp cầu trục) đổi theo ở đó. `distinctChoices.ts` bỏ lựa chọn cho ra cùng một hình.
  - Hàng cột tính ở `columnLines.ts`, chia từng bước như `frame.bay_lines` của máy chủ (đối chiếu 968 khối ở 202 bản thiết kế,
    không lệch). Sửa cách chia ở một bên thì sửa cả bên kia, test `columnLines.test.ts` giữ số của máy chủ.
  - Dốc xe (`basement.ts`) không quá 15 %, đặt giữa hai hàng cột của hầm. Luật `cot_chan_doc_xe` báo khi cột lấn vào lối xe, tức
    khoảng giữa hai tường chắn dốc (`RAMP_WALL`); cột góc lấn mép dốc trong bề dày tường chắn thì được.
  - Cầu trục thứ hai bỏ qua nhịp có văn phòng cao tới gần ray (`consistency._check_crane_path` giữ cùng ngưỡng 1 m).
- Dời khối (quyết định 97), ở `frontend/src/lib/design/`:
  - `moveUnit.ts` gom những gì dời cùng nhau (cả nhà, hay một khối và chỗ nó đang áp vào); `moveRange.ts` tính chỗ dời được trên mặt
    phẳng (dx, dy): ranh đất kể cả phần nhô ra (`site.blockEnvelope`: phào, lam, máng mái tôn), chỗ cấm là hình chữ nhật quanh vật
    khác, kéo vào chỗ cấm thì lấy chỗ được phép gần nhất; `moveBlock.ts` sinh thao tác và trổ lại cửa.
  - `reachability.ts` tính phòng nào đi tới được từ sân, cùng cách với luật `loi_di`. "Phòng có cửa" chưa đủ: cửa có thể mở ra chỗ
    khối vừa rời đi.
  - Máy chủ gộp cả lô dời thành một dòng "Dời khối … cùng mọi thứ trong đó" (`design_diff._moved_blocks`).
- Nhà phụ đứng rời (quyết định 97):
  - Chia mục ngoài trời cho từng nhà: lấy nhà gần nhất, riêng cột và bậc chạm sảnh hay ban công thì theo sảnh (`houses.owner`,
    `moveUnit.wholeHouse`, hai bên phải giống nhau). Không thì dời nhà bảo vệ kéo theo cột sảnh của nhà chính.
  - Cao độ không còn chỉ theo tầng: gọi `bt.elevation(tang, at)`, `bt.top(tang, at)` với `at` là một điểm trên mặt bằng. Quên `at` thì
    tường, mái, cửa của nhà phụ nằm ở cao độ của nhà chính. Chiều cao thông thuỷ của phòng: `ctx.clear_height(phong)`.
  - `frame.bay_lines` chia hàng cột theo từng nhà (`houses.house_blocks`), `columnLines.ts` làm y như vậy (`houseOf`).
  - Phào chân tường bỏ ở mép phòng hở: nó cao hơn mặt sàn nên thành gờ chắn xe, chắn đầu bậc lên hiên chùa.
  - Sân lát trước nhà lúc render tính theo tường ngoài gần đường nhất. Có nhà phụ thì `assembler.paved_yard` ghi sẵn sân vào IfcSite,
    không thì sân co lại chỉ còn tới lưng nhà bảo vệ.
  - Tìm chỗ: `outbuildingSpots.ts` dò dọc bốn ranh đất, bước 0,5 m; `yard.keepClear` là chỗ phải để trống (trước cửa, bậc, dốc xe và
    lối ra đường); `driveways.ts` loang từ mép đường xem xe rộng chừng đó vào được không (không tính bán kính quay). Khoảng cách
    1–2 m tới nhà chính là để đi lại; khoảng cách chống cháy lan xét riêng (gạch đầu dòng dưới).
- Khoảng cách chống cháy lan giữa các nhà trên khu đất (quyết định 98), luật `khoang_cach_nha`:
  - `rules/house_spacing.py` xét từng cặp nhà, đạt khi có một trong ba điều: đủ khoảng cách Bảng E.1, E.2; cụm nhà nhỏ hơn một khoang
    cháy nên được miễn (chú thích 5, 6 của E.1, chú thích 2a của E.2); hai mặt tường ít cửa so với khoảng cách (E.3, E.4). Mục 4.34
    bản 2022 nối khoảng cách với đường ranh giới bằng chữ "và", Sửa đổi 1:2023 đổi thành "hoặc".
  - `rules/fire_facades.py` giữ Bảng E.4 và đo phần hở của từng mặt tường trên mô hình đã dựng: cửa, kính, tôn, cạnh để trống đều
    tính là hở; tường xây coi như chịu lửa E 120. Bảng E.4b bản in có ô "2.5" là lỗi in của "25".
  - Giao diện (`lib/design/fireSpacing.ts`) chỉ nhận chỗ chắc chắn đạt dù mặt tường hở hết, nên khắt khe hơn máy chủ. Sửa một bên thì sửa
    bên kia: nhà nào tính là nhà kho, diện tích được miễn, xưởng cao suốt tính một tầng.
  - Giả định: bậc chịu lửa I–III, cấp S0, nhà xưởng và kho hạng C. Chưa xét: chữa cháy tự động (được giảm khoảng cách), tường ngăn cháy
    loại 1, nhà trên khu đất bên cạnh, đường cho xe chữa cháy.
  - Nhà ở riêng lẻ không áp; chùa chỉ cảnh báo vì nhà thờ cúng nằm ngoài phạm vi bắt buộc (mục 1.1.2b).
- `number_format.trimmed(x, 0)` từng cắt cả số 0 hàng chục: "quá 80 m" in thành "quá 8 m". Chỉ bỏ số 0 sau dấu phẩy.
- Màn chuyên sâu tải lại khi việc nền xong. Trùng lúc đang lưu thì `screens/editor/draftSync.ts` giữ bản vừa lưu rồi tải lại sau;
  trước đây cả hai câu trả lời bị bỏ, thay đổi đã lưu mà không hiện và mục vừa thêm không được chọn.
- Nhiều nhà trên một khu đất: `design/houses.py` tách các khối chạm nhau thành từng nhà. Luật nhóm `quy_chuan` chạy cho từng nhà,
  lời báo mở đầu bằng "nhà gồm khối …"; luật tính cho cả khu đất thì khai `ca_khu=True` (mật độ xây dựng, vượt ranh đất, tỷ lệ căn
  hộ nhỏ). Hai nhà đứng cùng hàng cột: `cranes.columns_on_line` chỉ lấy cột trong khối có cầu trục, không thì sinh dầm ray dài 0 m
  và không ghi được IFC.
- Khối thấp áp vào xưởng: tường xưởng phía trên nóc khối đó vẫn phải dựng (`walls.add_storey_walls`), và cột xưởng ở đó vẫn lùi
  sau lớp tôn (`steel_frame._behind_wall` xét từng tầng). Trước đây tầng trên bị hở, rồi cột lòi ra ngoài.
- So hai cạnh của khối để chọn trục thì trừ sai số `EPS`: khối vuông có cạnh 9,000000000000002 m từng đổi trục chia cột.
- Dốc xe (`BanThietKe.doc_xe`, quyết định 38): `design.queries.ramp_geometry` tính chiều dài, độ sâu, độ dốc;
  `circulation.add_ramps()` dựng IfcRamp (`stair_shapes.ramp`) và khoét cửa xe `<dốc>-LO` vào tường hầm tìm bằng `wall_on()`. Render
  (`landscape.ground`) khoét mặt cỏ và sân lát theo hình bao của IfcRamp; máy ảnh bỏ các đỉnh dưới cốt sân khi đặt khung.
- Mái bằng (`Mai.kieu = "bang"`, quyết định 39): `flat_roof.add_flat_roof()` dựng lớp mái (vai trò `mai_bang`) và tường chắn
  mái `<mái>-TC` (IfcWall PARAPET) theo các đoạn mép ngoài không tựa vào khối cao hơn (`chain_paths`). Phào tầng chỉ
  nhường chỗ cho mái chóp, nên tầng có mái bằng vẫn có gờ phân tầng.
- Cầu thang (quyết định 92): `library/u_stair.py::layout` chia bậc cho ô thang lọt lòng (bậc rộng 280, chiếu nghỉ sâu
  bằng bề rộng vế, phần dài thừa dồn về chân thang thành chiếu tới); `assembly/stairs.py` khoét lỗ sàn, thêm
  lan can `CT-<phòng>-LC` (dọc vế, cao 0,9 m) và `CT-<phòng>-LCT` (mép lỗ sàn tầng trên). `rong_ve_m` là bề rộng bản thang,
  chưa trừ lan can: luật so số này.
- Chiều thang (quyết định 96): `assembly/stair_planning.py` chọn chung cho cả chồng thang. `flip`: chân thang ở cạnh phải hay
  cạnh sau, khi đầu đó có lối vào ở nhiều tầng hơn (cửa, `mo_thong`). `swap`: vế 1 ở phía toạ độ lớn, khi cách xếp thường làm
  cửa vướng nhiều hơn (đo bằng `building/stairwell.py`, cùng thước với bộ luật). Ngang nhau thì giữ trái, trước. Mã dùng
  `StairLayout` phải đổi toạ độ qua `run/across` và `s_of/t_of`, không cộng thẳng vào `origin`.
- Dầm rơi vào lòng ô thang được `frame.py::clear_stairs` dời ra mép ô và gác lên hai dầm vuông góc (`kind = "thang"`). Hai
  mép ô đã có dầm, hoặc không có chỗ gác, thì dầm để nguyên (vd ô thang sâu bằng cả khối nhà có hàng cột giữa): luật
  `tren_dau_*` báo.
- Luật buồng thang (quyết định 93) ở `rules/stairwells.py` và `rules/stair_headroom.py` (trên đầu), đo trên thang đã dựng (`asm.stairs`), không trên số khai báo:
  - `chieu_toi_thang` (nhà ở), `chieu_toi_thoat_nan` (loại khác): từ bậc đầu ra tới tường hoặc lỗ sàn phải sâu ≥ bề rộng vế,
    ở cả sàn dưới lẫn sàn trên. Cạnh chân thang không có tường (`mo_thong`) thì tính cả sàn phòng bên ngoài.
  - `loi_vao_thang` (mọi loại): sau cửa phải có sàn; cánh không quét trúng bậc (`building/door_swing.py`, dùng chung với bản
    vẽ mặt bằng); phòng thang phải thông ở phía chân thang. Cửa thuộc phòng nào thì cánh mở vào phòng đó, nên muốn đổi
    chiều mở thì khai cửa ở phòng bên kia tường.
  - `canh_cua_thang` (cảnh báo, không áp nhà ở): cánh mở 90° mà chiếu thang còn hẹp hơn vế tối thiểu.
  - `tren_dau_thang` (nhà ở), `tren_dau_thoat_nan` (loại khác): `building/overhead.py` đo trên khối 3D từng điểm đặt chân,
    lấy bề rộng liền còn cao từ 2 m. Dầm, cột nhô vào sát tường được phép nếu phần còn lại đủ vế tối thiểu (0,7 m nhà ở,
    `required_flight` loại khác). Cột tính theo khung bao: khe giữa hai cánh thép chữ H không phải chỗ đi. Lưới đo 5 cm, sát
    ngưỡng thì đo lại ở 1 cm.
  - Chưa làm: cửa mở theo chiều thoát (3.2.10) vẫn ở danh sách chưa kiểm.
- Thang máy (quyết định 40): `slabs.shaft_holes()` khoét sàn cho cả phòng thang và thang máy; `shaft_stacks()` gom
  phòng thang máy chồng nhau, `add_lifts()` đặt một IfcTransportElement `TM-<phòng thấp nhất>` mỗi chồng.
- Từ vựng chung cư (quyết định 41, 42): `door_shapes.storefront` (cửa sổ `mat_kinh`), `lift_door`, `railing_shapes.glass_railing`
  (lan can `kinh`), gói `styles/hien_dai.json` (không có profile `chi_cua` nên không có chỉ cửa), `Tang.vat_lieu_tuong`
  (tra trong `materials.json`, sai tên là lỗi `vat_lieu`).
- Vách kính treo (quyết định 46): `building/facade.py` tính bố cục trên một đoạn mặt nhà (đố dọc, đố ngang, tấm kính, băng
  kính mờ, chỗ cửa đi); `walls.add_storey_walls()` coi phần mặt có vách kính như đoạn hở và ghi `glass_runs`;
  `add_glass_door()` lắp cửa đi vào vách; `add_curtain_walls()` dựng IfcCurtainWall `<vách>-<tầng>` không có hình, các phần có
  `Element.parent` để `ifc_writer` gộp bằng IfcRelAggregates. Luật `thieu_hinh` chấp nhận cấu kiện không hình có phần con
  có hình.
- Lưới cột (quyết định 47): `building/frame.py` `_even()` chia cạnh khối, `grid_point()`, cột giữa sàn mặt cắt vuông, dầm
  và ô sàn theo lưới; luật `cot_trong_loi` (`rules/functional.py`) áp cho mọi loại công trình.
- Lam che nắng, vườn mái (quyết định 48, 49): `facades.add_fins()` (IfcShadingDevice USERDEFINED/LOUVER, `Element.object_type`),
  `add_roof_garden()` (`<mái>-CO` thảm cỏ, `<mái>-BON` bồn cây), lan can kính mép mái `<mái>-LC` trong `add_flat_roof()`.
  Khối lượng: `VACH_KINH`, `LAM_NHOM`, `VUON_MAI`, `BON_CAY`.
- Chùa (quyết định 53–58): `building/geometry/roof.py` dựng mái cong (`curved_roof`: trường độ cao võng, góc vểnh và vươn, lưới
  theo từng mặt mái; `inner=` cho mái vành của chồng diêm), `co_diem()` (ván cổ diêm theo bụng tầng mái trên, cột trốn),
  `ornaments()` (bờ nóc, bờ dải, đầu kìm, đầu đao: ống quét `tube()` theo đường 3D, `curl()`). `curved_roof.add_curved_roof()` xếp
  một hoặc hai tầng mái, `free_corners()` bỏ vểnh ở góc nằm dưới mái khác. Khung gỗ: `Style.frame == "go"` →
  `building/frame.py` cột Ø `cot_go_m`, xà rộng 0,22 m, nhịp theo `khoi.nhip_x_m/nhip_y_m` (`_spans`); `concrete_frame.add_structure()`
  dựng `column_shapes.wood_column()` (chân tảng + thân thon) trên mặt nền, xà có thuộc tính `go = 1`. Cửa
  `panel_door()` (mẫu `buc_ban`). Khối lượng: `GO_COT`, `GO_XA`, `CHAN_TANG`, `LOP_NGOI_MUI_HAI`, `BO_MAI`, `DAU_DAO`,
  `CO_DIEM`; cột, xà gỗ không vào bê tông, cốp pha, thép. Sân lát: vai trò `san_truoc` → thuộc tính `san_truoc` của
  IfcSite → `landscape.ground()`. Trình xem web (`server/glb.py`) hiện khung có `lo_ra = 1` như ảnh render.
- Nhà xưởng (quyết định 59–67): khoảng thông của khối `thong_tang` tính ở `design.queries.hall_voids()` (dùng cho luật,
  diện tích sàn), `opening_room()` cho chiều cao cửa trên tường thông tầng, `crane_rails()`/`crane_span_lines()` cho cầu
  trục. `walls.add_storey_walls()` dựng tường mặt thông tầng một lần ở `tu_tang` cao tới `wall_top()` (đáy tôn mái nếu có
  mái tôn) và ghi cùng `WallRef` vào mọi tầng của khối; `add_exterior_wall()` tách gạch `<tầng>-TNnn` và tôn ốp `<tầng>-OTnn`
  (`Clad`); `cut_wall_layers()` khoét cửa qua mọi lớp. `add_slabs()` bỏ sàn trong lòng thông tầng và dưới mái tôn. Gói có
  `khung: thep` thì `add_structure()` gọi `add_steel_frame()`: cột chữ I (`column_runs` gộp các tầng trong lòng thông tầng),
  dầm chỉ ở cao độ có sàn hoặc mái của khối chứa nó, không dưới mái tôn. `building/steel_shapes.py` chứa phần thuần hình học:
  `ISection` và công thức tiết diện, `MetalRoof` (toạ độ dọc nóc s, ngang t; tôn sóng, cửa trời, lá chớp, úp nóc, đầu
  hồi, máng xối), `crane_meshes()`. `add_metal_roof()`, `add_rafters_and_purlins()` dựng IfcRoof GABLE_ROOF, tôn đầu hồi `<mái>-HOI1/2`, kèo
  `<mái>-KEOnn` theo `frame_lines()`, xà gồ `<mái>-XGnnn` (IfcMember PURLIN), cột cửa trời `<mái>-CTnnn`; `add_girts()` xà gồ
  tường `XGTnnn`; `add_cranes()` dầm ray `<ct>-DRnn`, vai cột `<ct>-VCnn`, cầu trục `<ct>`. `Extrusion.shape` cho
  `ifc_writer` ghi IfcIShapeProfileDef/IfcCShapeProfileDef thay cho đa giác. Cửa cuốn: `door_shapes.roller_door()`.
  Khối lượng: `THEP_KET_CAU`, `XA_GO`, `LOP_TON_SONG`, `OP_TON_TUONG`, `CUA_TROI`, `CUA_CUON`, `CAU_TRUC`, `NEN_XUONG`
  (thuộc tính `thep = 1` loại cấu kiện thép khỏi bê tông). Render: `materials.py` tạo sóng tôn; góc nhìn
  `ben_trong` (`biggest_space()`, `inside_view()`).

## Bộ chấm

```
eval/cases.toml ─► mỗi ca × 3 lần: phiên agent ở eval/ket-qua/<đợt>/<ca>/lan-k/ ─► IFC bản cuối
                   ─► grader.py: số tầng, chiều cao, hình bao, đếm lớp IFC, phòng, vật liệu ─► cham-ca.json
                   ─► bang-diem.json, bang-diem.md (dựng lại từ các thư mục, chạy lại ra cùng kết quả)
```

- Tên đợt chấm = model + dấu vân tay của lời dặn, công cụ, tiêu chí ảnh, số vòng: đổi prompt là sang đợt mới để so sánh.
- Thứ tự lần 1 mọi ca rồi lần 2, lần 3. Hết lượt ngày thì dừng cả bộ; chạy lại là bỏ qua lần đã xong, làm tiếp lần dở.
- Kết quả chấm lưu kèm khoá (mong_doi, chuẩn, phiên bản máy chấm): đổi một trong số đó là tự chấm lại, không gọi AI.

```bash
.venv/Scripts/python -m backend cham-ca [--ca 02,03,12] [--lan 3] [--khong-render]
```

## Chạy Blender ổn định, nhẹ máy

- Mỗi lúc chỉ một tiến trình Blender (file khoá `out/.blender.lock`).
- `blender -b -t 4`: giới hạn 4 luồng CPU. Render EEVEE với số mẫu có giới hạn; độ phân giải tối đa 1920×1200.
- Có giới hạn thời gian (mặc định 600 giây); quá hạn thì dừng tiến trình và chạy lại một lần.
- Nhật ký đầy đủ của Blender ghi vào `out/<tên>/render/blender.log`.

## Cảnh render (`backend/outputs/render/blender/`)

- Vật liệu lấy theo tên kiểu bề mặt trong IFC, tra bảng `backend/building/library/materials.json`. Vật liệu có `van` dùng bộ ảnh PBR trong `.tools/textures/<van>/` (Color, Roughness, Displacement), không cần UV: chiếu hộp theo toạ độ thế giới (`co_van_m` = kích thước thật của một ô ảnh); mái (`anh_xa: "mai"`) trải ảnh dọc theo dốc mái. `nhuom` nhân màu `mau` vào ảnh, `loi` là độ nổi khối.
- Nền cỏ rộng 3 km (che hết phần trời dưới đường chân trời) ở cao độ sân `cot_san_m` (đọc từ pset `BimAgent_KhuDat` của `IfcSite`), sân lát trước nhà rộng bằng công trình (không tính tường hầm). Chỗ có IfcRamp thì cỏ và sân lát được khoét lỗ.
- Các mặt nằm ngang (cỏ, sân lát, đường) không được chồng nhau cách vài mm: nhìn từ xa bộ đệm độ sâu không phân biệt nổi, cỏ hiện đè lên sân (gặp ở nhà xưởng, chung cư). Chỗ có sân, đường thì khoét mặt cỏ.
- Máy ảnh: hướng nhìn cố định, khoảng cách tìm nhị phân sao cho mọi đỉnh của công trình nằm gọn trong khung; căn giữa bằng dịch ống kính (shift), nên ảnh tầm mắt giữ các cạnh đứng thẳng.
- Nắng chiếu từ phía trước bên phải (`sun_azimuth` 300°, cao 38°): mặt tiền sáng, mặt bên trái trong bóng, có bóng đổ rõ.
- Tham số góc nhìn, nắng, độ phơi sáng có thể đổi qua `extra` của `runner.render()` (`azimuth`, `elevation`, `eye_azimuth`, `sun_azimuth`, `sun_elevation`, `exposure`, `fill`).
- Góc nhìn `ben_trong` (xuất tự chụp cho xưởng, chùa; nhà khác thì gọi `--views ben_trong`): máy ảnh trong IfcSpace có thể tích lớn nhất, đèn vùng sát mái không đổ bóng (`in_power`, `lens_in`, `shift_in`).
- Danh sách góc của từng công trình ở `render/views.py`; tên file ảnh, góc đứng nhìn (`CORNERS`) ở `blender/viewpoints.py`. Góc mặc định là `cat_1.png`, phía khác là `cat_1-sau_phai.png`. Khi so hai tầng giống nhau thì bỏ số tầng trong tên phòng (agent hay ghi "Căn 1 T2", "Căn 1 T3"). Đi sang phía khác thì nắng xoay theo để mặt nhìn thấy vẫn sáng, cây chắn trước ống kính được ẩn.
- Ảnh cắt ngang (`cat_<số thứ tự tầng>`, `blender/cutaway.py`): cắt bản sao của từng cấu kiện bằng `bisect_plane`, chụp xong trả cảnh về như cũ. Chỉ bịt và tô đậm mặt cắt của tường, cột, sàn, thang, dốc; lan can, cửa, đố kính thì không. Cấu kiện nằm trọn trên mặt cắt thì ẩn.
  - Cột, dầm nằm khuất trong tường vốn không nạp vào cảnh; ảnh cắt và ảnh trong lòng nhà nạp thêm cột đứng giữa sàn (`load_inner_columns`), thu nhỏ 2 mm để không chớp với mặt tường.
  - IFC chưa có lớp hoàn thiện sàn, nên gạch lát trong ảnh vẽ theo phòng nào được tính lát gạch trong bảng khối lượng (`UNTILED` là các loại phòng không lát).
  - Tên phòng nằm ngang ở cao độ mặt cắt, dịch về phía máy ảnh để rơi đúng giữa phần sàn nhìn thấy; xoay cho người đứng ở phía đó đọc xuôi. Cỡ chữ theo bề rộng nhà; phòng quá nhỏ thì bỏ tên.
  - Bỏ nắng thẳng thì sàn ám xanh màu trời: ảnh cắt cân bằng trắng 7400 K.
  - Tầng hầm: ẩn cảnh quan, cắt cả mặt đất ở cùng cao độ.

## Bẫy đã gặp

- **Không gọi `bpy.ops.wm.read_factory_settings()` và không chạy Blender với `--factory-startup`.** Cả hai tắt Bonsai, và Blender xoá luôn các thư viện đi kèm Bonsai trong `.tools/.../extensions/.local`. Lần mở sau Blender tự cài lại, nhưng tiến trình đang chạy sẽ lỗi (`No geometry kernel registered`). Muốn cảnh trống thì tự xoá đối tượng.
- `ifcopenshell.api.unit.assign_unit()` không truyền gì thì mặc định là **milimét**. Dự án luôn gán mét tường minh.
- Tên vật liệu trong `ifcopenshell.geom`: `material.name` chỉ là kiểu `IfcSurfaceStyleShading-94`. Tên thật lấy từ `file.by_id(material.instance_id()).Name`.
- `bmesh.ops.triangle_fill` nhận mọi cạnh của mặt cắt một lần thì nối các vòng rời nhau thành một mảng đen (gặp ở hàng lan can kính). Phải tách từng vòng kín rồi bịt từng nhóm vòng ngoài và lỗ của nó (`rings.py`).
- Phông Inter đi kèm Blender mất nét ngang của chữ A hoa có dấu khi dựng thành hình khối. Tên phòng dùng DejaVu Sans đi kèm matplotlib.
- Cỏ phủ kín dưới sàn tầng 1, nên lỗ thang xuống hầm nhìn từ trên thấy cỏ. Nền cỏ phải khoét theo các phòng của tầng hầm.
- Trang web đọc ảnh trong lúc Blender đang ghi thì được nửa ảnh và giữ luôn bản hỏng. Render riêng một góc ghi vào thư mục tạm rồi mới đổi chỗ; đường dẫn ảnh kèm giờ ghi.
- Profile đặt trên mặt phẳng XZ để khoét qua tường: trục đùn phải là (0, −1, 0) thì trục Y cục bộ mới hướng lên.
- ifcopenshell.draw 0.9.0.post1: `cells=True` văng lỗi (tắt, tự tô vùng cắt bằng shapely); `door_arcs` không vẽ gì với cửa của dự án (tự vẽ); không có `addDrawing` trong Python nên mặt cắt tự chọn phải đặt bằng IfcAnnotation `DRAWING`, và **nhiều camera trong một lượt làm mất cấu kiện**: cấu kiện nằm trước mặt phẳng của camera này cũng biến khỏi hình của camera kia. Mỗi camera một lượt.
- Mặt bằng của lõi vẽ không có mặt đất: móng lộ ra quanh nhà. Bỏ IfcFooting khi vẽ.
- google-genai: sai key trả **400** (`API_KEY_INVALID`), không phải 401/403. SDK mặc định không tự thử lại; thử lại do `ai/base.py` làm.
- google-genai: `HttpOptions.timeout` được gửi lên máy chủ thành header `X-Server-Timeout`; quá hạn thì Gemini trả **504** "Deadline expired". Bản thiết kế lớn (2 tầng ~20 phòng) viết mất hơn 3 phút, nên thời hạn mỗi lượt là 10 phút và quá giờ chỉ gọi lại 1 lần (gửi lại y nguyên thường lại quá giờ).
- Đếm phòng theo từ khoá trong tên: "WC phòng ngủ 1" chứa chữ "ngủ". Tiếng Việt đặt danh từ chính lên đầu nên máy chấm tính mỗi phòng cho từ khoá xuất hiện sớm nhất.
- Các bẫy của bản cũ: [legacy-v1.md](legacy-v1.md) mục 5.
