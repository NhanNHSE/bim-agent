# Bản cũ (legacy-v1): chắt lọc để xây lại

> Viết ngày 2026-12-03, khi chủ dự án quyết định bỏ toàn bộ bản cũ và xây lại từ đầu trên nhánh `rebuild`.
> Bản cũ gồm hai lần làm:
> - repo này đến tag `legacy-v1`;
> - repo BIM-Assistant (2026-11-06 → 11-09), một lần viết lại đã dừng ở bước 2/9. Repo này được xoá khỏi GitHub, chỉ giữ bản trên máy.
>
> Tài liệu này chỉ mang sang **kiến thức**, không mang code. Đường dẫn file trong tài liệu tính từ gốc repo ở tag `legacy-v1`. Xem bằng `git show legacy-v1:<đường dẫn>`.
> Các quyết định sản phẩm cũ (mục 4) **chưa được xác nhận lại** cho bản mới.

---

## 1. Vì sao bỏ: kết quả trông kém

Chủ dự án đánh giá mô hình sinh ra "trông như đồ chơi". Nguyên nhân nằm ở **cách làm**, không phải ở code lộn xộn, nên chỉ viết lại code thì sẽ không hết:

| Nguyên nhân | Bằng chứng trong code cũ |
|---|---|
| **Mọi cấu kiện là khối hộp đùn.** Cửa không có khung, cửa sổ không có đố, bậc thang là các hộp chồng lên nhau, không có nội thất. | `backend/src/design_core/building.py`: mọi cấu kiện đi qua `_box_mm` / `_multi_box_mm` (`IfcExtrudedAreaSolid` hình chữ nhật). |
| **Hiển thị thô.** Màu phẳng, `MeshPhongMaterial` + `flatShading`, không có chất liệu PBR, ánh sáng môi trường hay bóng mềm. Three.js r128 (2021). | `frontend/js/ifc-upload.js` `_loadRealGeometry`. |
| **Viewer web hỏng đơn vị.** Hình học trả về theo mét nhưng viewer nhân thêm 0,001, nên nhà 18 m chỉ còn 18 mm và bị mặt phẳng cắt gần (0,1 m) cắt mất. | `frontend/js/ifc-upload.js` dòng `const scale = 0.001`. Viewer độc lập `make_viewer.py` không bị lỗi này. |
| **Mặt bằng là các hình chữ nhật xếp khít.** Bộ giải tối ưu diện tích phòng, không tối ưu tính hợp lý hay vẻ đẹp kiến trúc. | `backend/src/design_core/layout.py` (OR-Tools CP-SAT, lưới 100 mm). |

**Hệ quả cho bản mới:** việc đầu tiên là chốt **mức "đạt" về hình ảnh**, có ảnh mẫu đi kèm, rồi mới chọn kiến trúc. Có hai hướng đang cân nhắc:
- **A:** dựa vào công cụ dựng hình có sẵn, ví dụ Blender + Bonsai, vốn có cửa, cửa sổ, cầu thang tham số và render như thật;
- **B:** tự dựng, kèm thư viện cấu kiện chi tiết, chất liệu PBR và viewer glTF hiện đại.

---

## 2. Bài học quy trình: vì sao hai lần đều "loạn"

| Vấn đề | Cách tránh |
|---|---|
| Một repo chứa hai sản phẩm không nối với nhau (chatbot QCVN và bộ sinh nhà), cộng thêm bộ sinh nhà cũ và bộ sinh cầu | Một sản phẩm. Phần không dùng thì không làm |
| Hướng đi đổi liên tục (chat → IFC → trông thật → thông tin BIM) | Roadmap một trang, lời thường; đổi hướng phải được chủ dự án duyệt |
| Ba bộ điều phối chat làm cùng một việc | Mỗi chức năng chỉ có một cách làm |
| Báo cáo nhiều thuật ngữ | Mỗi bước kết thúc bằng một demo xem được và 3–5 dòng lời thường |
| Kiểm tra tự động chỉ đo "đúng hình học" (0 lỗi va chạm, tường nối…), không đo "trông có đạt không" | Có tiêu chí nghiệm thu **bằng mắt**, so với ảnh mẫu, ngay từ bước đầu |
| Lần viết lại thứ nhất (BIM-Assistant) đi lại đúng con đường cũ (CP-SAT → hộp IFC) nên không giải quyết được vấn đề hình ảnh | Đổi cách làm trước, sau đó mới viết code |
| Test nghiệm thu do Claude viết đôi khi sai số liệu | Chạy thử test trên một bản dựng tham chiếu trước khi giao việc |

---

## 3. Bản cũ có gì

### 3.1 Kiến trúc

```
Trình duyệt (HTML + JS + Three.js r128)
   │
Nginx ── FastAPI ──┬── PostgreSQL (tài khoản, hội thoại, nhật ký)
                   ├── Redis (giới hạn tần suất)
                   ├── Qdrant (vector QCVN, IFC; FastEmbed 384 chiều)
                   ├── Neo4j (đồ thị quy chuẩn)
                   └── Gemini API
```

Có 6 dịch vụ Docker, nhưng bộ sinh nhà không cần dịch vụ nào: nó chỉ là thư viện Python cộng một trang xem 3D.

| Thư mục (`backend/src/`) | Vai trò | Cỡ |
|---|---|---|
| `design_core/` | Bộ sinh nhà phố: chương trình → xếp mặt bằng CP-SAT → IFC4 | ~2.500 dòng |
| `model_checks/` | 8 kiểm tra IFC: schema, đủ lớp, lỗ mở, tường nối, cột trên trục, phòng, kích thước, va chạm | ~350 dòng |
| `data_pipeline/` | Crawl và parse QCVN (vbpl.vn, khoảng 69 văn bản, 4.160 điều khoản), parse IFC, hình học cho viewer, bộ sinh nhà/cầu **cũ** | ~3.000 dòng |
| `rag/`, `agents/`, `knowledge_graph/`, `embeddings/` | Chatbot QCVN (GraphRAG) | ~2.800 dòng |
| `api/`, `core/`, `database/` | API, JWT, rate limit, audit | ~1.300 dòng |
| `frontend/` | Giao diện chat + viewer IFC | ~2.900 dòng JS |

Luồng IFC → 3D: `ifcopenshell.geom.create_shape` (toạ độ thế giới, mét) chuyển mỗi `IfcProduct` thành lưới tam giác + màu + metadata, lưu thành JSON (có cache); Three.js dựng `BufferGeometry`, đổi trục Z lên thành Y.

### 3.2 Đáng tham khảo khi làm lại

| File | Ghi chú |
|---|---|
| `backend/src/design_core/program.py`, `typologies/nha_pho/{rules,samples}.json` | Mô tả đầu vào nhà phố; số liệu nằm trong dữ liệu, có nguồn |
| `backend/src/design_core/layout.py` | CP-SAT tất định; tầng điển hình dùng chung mặt bằng |
| `backend/src/model_checks/checks.py` | 8 kiểm tra IFC tự động |
| `backend/src/data_pipeline/ifc_geometry.py` | IFC → lưới tam giác |
| `backend/scripts/render_model.py` | IFC → ảnh PNG (trục đo + mặt bằng) để nghiệm thu bằng mắt |
| Viewer độc lập `make_viewer.py` | Một file HTML xem 3D không cần server: đổ bóng, lọc tầng, bấm chọn cấu kiện. **Không có trong git**; trên máy ở `.agent/legacy/backend-local/tests/outputs/` |
| `.github/workflows/ci.yml` | Lint, gitleaks, test, pip-audit |
| `backend/src/core/` | JWT, rate limit, xử lý lỗi; đã qua review bảo mật (nên thay `passlib` bằng `bcrypt`) |
| Pipeline QCVN (`scripts/crawl_vbpl_bxd.py`, `data_pipeline/qcvn_text_parser.py`, `chunker.py`) | Dùng khi tới phần quy chuẩn |

### 3.3 Không dùng lại
- Bộ sinh nhà cũ `ifc_generator_v2.py`: LLM điền khoảng 40 con số rồi code đặt khối hộp.
- Bộ sinh cầu (`ifc_bridge_generator.py`): ngoài phạm vi.
- Ba bộ điều phối chat trùng nhau.
- LLM tự sinh Cypher: rủi ro bảo mật.
- `frontend/js/ifc-upload.js`: 1.270 dòng làm lẫn nhiều việc, lại có lỗi đơn vị.

---

## 4. Quyết định sản phẩm cũ (2026-11-06), cần xác nhận lại

1. Người dùng: kỹ sư và kiến trúc sư Việt Nam.
2. Đầu ra: 3D (IFC4 + xem trên web) và 2D (PDF/DXF), sinh từ **cùng một mô hình**, kèm thông tin BIM và khối lượng.
3. Tạm hoãn QCVN cho tới khi người dùng ưng ý; mọi file xuất ra ghi "Chưa kiểm tra theo QCVN/TCVN".
4. Làm lần lượt từng loại công trình: nhà phố → chung cư thấp tầng → văn phòng, trường học → biệt thự.
5. LLM không sinh hình học; LLM chỉ đọc mô tả để lập danh sách phòng. Chọn model bằng golden set; chưa quan tâm chi phí.

---

## 5. Kiến thức kỹ thuật đã trả giá mới biết

**OR-Tools**
- Ghim `ortools==9.12.4544` (numpy 1.26, protobuf 5.29.6). Bản 9.14 kéo theo protobuf có CVE; bản 9.15 cần numpy 2.
- **Lỗi của 9.12:** `add_abs_equality(t, x - c)`, khi biểu thức có hằng số, bị dựng sai. Cách tránh: tạo biến `diff == x - c` rồi mới lấy abs.
- Để kết quả tất định: `num_workers=8`, `interleave_search=True`, `random_seed=0`, `max_deterministic_time`. Không dùng giới hạn thời gian thực.

**ifcopenshell 0.8.1**
- `api.geometry.*` nhận **mét**. Riêng `add_door_representation` và `add_window_representation` nhận **mm** (đơn vị project).
- `add_railing_representation` bị lỗi (`Usecase.settings`); lan can phải tự dựng.
- Đọc màu vật liệu: `mat.diffuse.r()/g()/b()`, chỉ khi `mat.instance is not None`.
- Muốn có độ trong suốt (kính) thì dùng `IfcSurfaceStyleRendering`.
- `geom.create_shape` tự khoét lỗ mở.
- Lưới trục của API cần `mathutils` (Blender), nên phải tự tạo `IfcGridAxis` + `IfcPolyline`.
- `geom.tree.add_iterator(include=...)` không nạp gì; phải nạp từng shape.

**LLM:** `gemini-2.5-*` dừng vào 2026-12-01. Đặt model qua cấu hình, sau một lớp client chung.

**FastEmbed:** ghim `0.4.1`; bản ≥ 0.6 đổi cách tính vector, truy hồi kém đi mà không báo lỗi.

**Số liệu nhà phố** (nguồn trích lại, chờ kỹ sư duyệt)

| Mục | Giá trị |
|---|---|
| Chiều cao tầng | 3,9 / 3,6 / 3,3 m (tối thiểu 3,0 m) |
| Ban công đua | 0 nếu lộ giới < 7 m; ≤ 1,2 m nếu lộ giới ≥ 7 m |
| Lan can | cao 1,1 m |
| Bậc thang | cao 150–180 mm, rộng 250–270 mm |

Nguồn: phụ lục quy hoạch Lai Châu (trích QCVN 01:2021) và TCVN 4451:2012 (trích lại). TCVN 13967:2024 phải trả phí, chưa đọc.

**Môi trường máy**
- Máy hay tự khởi động lại, nên không cho gì tự chạy khi mở máy.
- Docker chạy trong WSL Ubuntu-24.04, chỉ bật khi cần.
