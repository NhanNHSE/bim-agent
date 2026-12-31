// Màn 1: mô tả công trình. Ô Tỉnh/thành và Phong cách ẩn tới khi có thật (quyết định 27).
import { useEffect, useState } from "react";
import { errorText, getJson, sendJson, type SampleDescription } from "../../api";
import { Link, navigate } from "../../router";
import { ReadyMade } from "./ReadyMade";

export type ProjectSummary = {
  ma: string;
  tieu_de: string;
  sua_luc: string;
  phien_ban: number | null;
  trang_thai: string;
  nhan: string;
  muc: "dat" | "canh_bao" | "loi" | "trung";
  anh: string | null;
};

function ArrowIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path
        d="M4 9 H14 M10 5 L14 9 L10 13"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function HouseSketch() {
  return (
    <svg viewBox="0 0 160 120" width="160" height="120" aria-hidden="true">
      <polygon points="20,70 80,40 140,70 80,100" fill="#DDE5D6" />
      <polygon points="52,66 80,52 80,92 52,106" fill="#F1E9D8" stroke="#3B3F46" strokeWidth="1" />
      <polygon points="80,52 116,70 116,110 80,92" fill="#DED2BB" stroke="#3B3F46" strokeWidth="1" />
      <polygon points="46,66 80,36 122,70 80,92" fill="#A8553A" stroke="#3B3F46" strokeWidth="1" />
    </svg>
  );
}

const STEPS = [
  ["Bạn mô tả bằng lời", "Ngắn hay dài đều được. Phần bạn không nói, agent tự quyết và ghi lại giả định."],
  [
    "Agent thiết kế, kiểm tra, tự sửa",
    "Kiểm công năng, quy chuẩn, kết cấu sơ bộ; còn lỗi thì tự sửa và kiểm lại. Bạn xem được từng bước.",
  ],
  ["Nhận mô hình và hồ sơ", "Xem 3D, ảnh đẹp, file IFC, bản vẽ PDF và DXF, bảng khối lượng và chi phí ước tính."],
];

export default function StartScreen() {
  const [description, setDescription] = useState("");
  const [samples, setSamples] = useState<SampleDescription[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const start = async () => {
    setCreating(true);
    setCreateError(null);
    try {
      const { ma } = await sendJson<{ ma: string }>("/api/du-an", { mo_ta: description });
      navigate(`/du-an/${ma}`);
    } catch (e) {
      setCreateError(errorText(e));
      setCreating(false);
    }
  };

  useEffect(() => {
    getJson<SampleDescription[]>("/api/mo-ta-mau").then(setSamples, () => setSamples([]));
    getJson<ProjectSummary[]>("/api/du-an").then(setProjects, (e) => {
      setProjects([]);
      setError(errorText(e));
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
          if (description.trim() && !creating) start();
        }}
      >
        <div className="truong">
          <label htmlFor="mo-ta">Mô tả công trình</label>
          <textarea
            id="mo-ta"
            rows={6}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Ví dụ: Biệt thự 3 tầng phong cách tân cổ điển trên đất 15 × 20 m, mái Thái lợp ngói nâu đỏ, sảnh có 4 cột tròn đỡ ban công tầng 2…"
          />
        </div>

        {samples.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <span className="chu-phu" style={{ fontSize: 13 }}>
              Chưa biết viết gì? Bấm thử một mô tả mẫu:
            </span>
            <div className="mau">
              {samples.map((m) => (
                <button
                  key={m.nhan}
                  type="button"
                  className="nut nut-vien-tron"
                  onClick={() => setDescription(m.mo_ta)}
                >
                  {m.nhan}
                </button>
              ))}
            </div>
          </div>
        )}

        {createError && <p className="bao-loi">{createError}</p>}
        <div className="hang">
          <button type="submit" className="nut nut-chinh" disabled={!description.trim() || creating}>
            {creating ? "Đang tạo dự án…" : "Bắt đầu thiết kế"}
            <ArrowIcon />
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

      <ReadyMade />

      <section id="du-an" aria-labelledby="tieu-de-du-an" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <h2 id="tieu-de-du-an" style={{ fontSize: 20 }}>
          Dự án gần đây
        </h2>
        {error && <p className="bao-loi">{error}</p>}
        {projects === null && <p className="chu-phu">Đang tải…</p>}
        {projects?.length === 0 && !error && (
          <div className="the trong">
            Chưa có dự án nào. Viết mô tả rồi bấm “Bắt đầu thiết kế”, hoặc mở một căn mẫu ở trên.
          </div>
        )}
        {projects && projects.length > 0 && (
          <div className="luoi-3">
            {projects.map((d) => (
              <Link key={d.ma} href={`/du-an/${d.ma}`} className="the the-du-an">
                <div className="anh">{d.anh ? <img src={d.anh} alt="" /> : <HouseSketch />}</div>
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

      <section
        id="cach-hoat-dong"
        aria-labelledby="tieu-de-cach"
        style={{ display: "flex", flexDirection: "column", gap: 14 }}
      >
        <h2 id="tieu-de-cach" style={{ fontSize: 20 }}>
          Cách hoạt động
        </h2>
        <ol className="danh-sach-buoc luoi-3">
          {STEPS.map(([title, detail], i) => (
            <li key={title} className="the buoc">
              <span className="so-buoc">BƯỚC {i + 1}</span>
              <span className="tieu-de">{title}</span>
              <span className="ta">{detail}</span>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
