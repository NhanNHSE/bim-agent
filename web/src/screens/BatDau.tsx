// Màn 1: mô tả công trình. Ô Tỉnh/thành và Phong cách ẩn tới khi có thật (quyết định 27).
import { useEffect, useRef, useState } from "react";
import { guiFile, guiJson, layJson, LoiApi, type CanMau, type MoTaMau } from "../api";
import { Link, navigate } from "../router";

export type DuAnTomTat = {
  ma: string;
  tieu_de: string;
  sua_luc: string;
  phien_ban: number | null;
  trang_thai: string;
  nhan: string;
  muc: "dat" | "canh_bao" | "loi" | "trung";
  anh: string | null;
};

function MuiTen() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path d="M4 9 H14 M10 5 L14 9 L10 13" fill="none" stroke="#FFFFFF" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function NhaPhac() {
  return (
    <svg viewBox="0 0 160 120" width="160" height="120" aria-hidden="true">
      <polygon points="20,70 80,40 140,70 80,100" fill="#DDE5D6" />
      <polygon points="52,66 80,52 80,92 52,106" fill="#F1E9D8" stroke="#3B3F46" strokeWidth="1" />
      <polygon points="80,52 116,70 116,110 80,92" fill="#DED2BB" stroke="#3B3F46" strokeWidth="1" />
      <polygon points="46,66 80,36 122,70 80,92" fill="#A8553A" stroke="#3B3F46" strokeWidth="1" />
    </svg>
  );
}

const BUOC = [
  ["Bạn mô tả bằng lời", "Ngắn hay dài đều được. Phần bạn không nói, agent tự quyết và ghi lại giả định."],
  [
    "Agent thiết kế, kiểm tra, tự sửa",
    "Kiểm công năng, quy chuẩn, kết cấu sơ bộ; còn lỗi thì tự sửa và kiểm lại. Bạn xem được từng bước.",
  ],
  ["Nhận mô hình và hồ sơ", "Xem 3D, ảnh đẹp, file IFC, bản vẽ PDF và DXF, bảng khối lượng và chi phí ước tính."],
];

/** Bắt đầu không cần agent: mở một căn mẫu đã duyệt, hoặc mở lại file bản thiết kế đã lưu. */
function CoSan() {
  const [ds, setDs] = useState<CanMau[]>([]);
  const [dang, setDang] = useState<string | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const chonFile = useRef<HTMLInputElement>(null);
  useEffect(() => {
    layJson<CanMau[]>("/api/can-mau").then(setDs, (e: Error) => setLoi(e.message));
  }, []);
  const mo = async (khoa: string, gui: () => Promise<{ ma: string }>) => {
    setDang(khoa);
    setLoi(null);
    try {
      navigate(`/du-an/${(await gui()).ma}`);
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
      setDang(null);
    }
  };
  return (
    <section id="co-san" aria-labelledby="tieu-de-co-san" className="co-san">
      <div className="hang-giua">
        <h2 id="tieu-de-co-san">Bắt đầu từ bản có sẵn</h2>
        <button type="button" className="nut nut-nho" disabled={dang !== null} onClick={() => chonFile.current?.click()}>
          {dang === "file" ? "Đang mở…" : "Mở file bản thiết kế"}
        </button>
        <input
          ref={chonFile}
          type="file"
          accept=".json,application/json"
          hidden
          aria-label="Chọn file bản thiết kế"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = ""; // chọn lại đúng file đó lần nữa vẫn nhận
            if (f) mo("file", () => guiFile<{ ma: string }>("/api/du-an/tu-file", f));
          }}
        />
      </div>
      <p className="chu-phu nho">
        Không cần agent, không gọi AI: mở một căn mẫu rồi tự sửa phòng, cửa, vật liệu ở chế độ chuyên sâu; bản vẽ và chi phí
        xuất đủ như thường. File bản thiết kế (.json) tải ở mục “Tải về” của mỗi dự án, chép sang máy khác mở lại được.
      </p>
      {loi && (
        <p className="bao-loi" role="alert">
          {loi}
        </p>
      )}
      <div className="luoi-3">
        {ds.map((m) => (
          <button
            key={m.ma}
            type="button"
            className="the the-du-an the-mau"
            disabled={dang !== null}
            onClick={() => mo(m.ma, () => guiJson<{ ma: string }>("/api/du-an/tu-mau", { ma: m.ma }))}
          >
            <span className="anh">
              <img src={m.anh} alt="" loading="lazy" />
            </span>
            <span className="noi-dung">
              <span className="ten">{m.ten}</span>
              <span className="chu-phu nho-hon">{dang === m.ma ? "Đang mở…" : m.ta}</span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

export default function BatDau() {
  const [moTa, setMoTa] = useState("");
  const [mau, setMau] = useState<MoTaMau[]>([]);
  const [duAn, setDuAn] = useState<DuAnTomTat[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dangTao, setDangTao] = useState(false);
  const [loiTao, setLoiTao] = useState<string | null>(null);

  const batDau = async () => {
    setDangTao(true);
    setLoiTao(null);
    try {
      const { ma } = await guiJson<{ ma: string }>("/api/du-an", { mo_ta: moTa });
      navigate(`/du-an/${ma}`);
    } catch (e) {
      setLoiTao(e instanceof LoiApi ? e.message : String(e));
      setDangTao(false);
    }
  };

  useEffect(() => {
    layJson<MoTaMau[]>("/api/mo-ta-mau").then(setMau, () => setMau([]));
    layJson<DuAnTomTat[]>("/api/du-an").then(setDuAn, (e) => {
      setDuAn([]);
      setLoi(e instanceof LoiApi ? e.message : String(e));
    });
  }, []);

  return (
    <main className="man-bat-dau">
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <h1>Mô tả công trình bạn muốn xây</h1>
        <p className="mo-dau">
          Viết như đang nói chuyện với kiến trúc sư. Agent tự thiết kế phần bạn không nói, kiểm tra công năng, quy chuẩn và
          kết cấu, tự sửa cho tới khi đạt, rồi dựng mô hình 3D, bản vẽ và bảng khối lượng.
        </p>
      </div>

      <form
        aria-label="Nhập mô tả"
        className="the o-mo-ta"
        onSubmit={(e) => {
          e.preventDefault();
          if (moTa.trim() && !dangTao) batDau();
        }}
      >
        <div className="truong">
          <label htmlFor="mo-ta">Mô tả công trình</label>
          <textarea
            id="mo-ta"
            rows={6}
            value={moTa}
            onChange={(e) => setMoTa(e.target.value)}
            placeholder="Ví dụ: Biệt thự 3 tầng phong cách tân cổ điển trên đất 15 × 20 m, mái Thái lợp ngói nâu đỏ, sảnh có 4 cột tròn đỡ ban công tầng 2…"
          />
        </div>

        {mau.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <span className="chu-phu" style={{ fontSize: 13 }}>
              Chưa biết viết gì? Bấm thử một mô tả mẫu:
            </span>
            <div className="mau">
              {mau.map((m) => (
                <button key={m.nhan} type="button" className="nut nut-vien-tron" onClick={() => setMoTa(m.mo_ta)}>
                  {m.nhan}
                </button>
              ))}
            </div>
          </div>
        )}

        {loiTao && <p className="bao-loi">{loiTao}</p>}
        <div className="hang">
          <button type="submit" className="nut nut-chinh" disabled={!moTa.trim() || dangTao}>
            {dangTao ? "Đang tạo dự án…" : "Bắt đầu thiết kế"}
            <MuiTen />
          </button>
          <span className="chu-phu" style={{ fontSize: 14 }}>
            Mô tả có chỗ mâu thuẫn thì agent sẽ hỏi lại trước khi dựng.
          </span>
        </div>

        <p className="luu-y">
          Kết quả để tham khảo ý tưởng. Phần kiểm quy chuẩn và kết cấu chỉ ở mức sơ bộ, cần kỹ sư có chứng chỉ kiểm tra
          trước khi dùng để xây.
        </p>
      </form>

      <CoSan />

      <section id="du-an" aria-labelledby="tieu-de-du-an" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <h2 id="tieu-de-du-an" style={{ fontSize: 20 }}>
          Dự án gần đây
        </h2>
        {loi && <p className="bao-loi">{loi}</p>}
        {duAn === null && <p className="chu-phu">Đang tải…</p>}
        {duAn?.length === 0 && !loi && (
          <div className="the trong">Chưa có dự án nào. Viết mô tả rồi bấm “Bắt đầu thiết kế”, hoặc mở một căn mẫu ở trên.</div>
        )}
        {duAn && duAn.length > 0 && (
          <div className="luoi-3">
            {duAn.map((d) => (
              <Link key={d.ma} href={`/du-an/${d.ma}`} className="the the-du-an">
                <div className="anh">{d.anh ? <img src={d.anh} alt="" /> : <NhaPhac />}</div>
                <div className="noi-dung">
                  <span className="ten">{d.tieu_de}</span>
                  <span className="chu-phu" style={{ fontSize: 13 }}>
                    {d.sua_luc}
                    {d.phien_ban ? ` · phiên bản ${d.phien_ban}` : ""}
                  </span>
                  <span className={`nhan nhan-${d.muc.replace("_", "-")}`}>{d.nhan}</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section id="cach-hoat-dong" aria-labelledby="tieu-de-cach" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <h2 id="tieu-de-cach" style={{ fontSize: 20 }}>
          Cách hoạt động
        </h2>
        <ol className="danh-sach-buoc luoi-3">
          {BUOC.map(([tieuDe, ta], i) => (
            <li key={tieuDe} className="the buoc">
              <span className="so-buoc">BƯỚC {i + 1}</span>
              <span className="tieu-de">{tieuDe}</span>
              <span className="ta">{ta}</span>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
