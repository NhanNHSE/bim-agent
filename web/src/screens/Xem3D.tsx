// Khung xem 3D ở màn kết quả: trình xem three.js + nút góc nhìn, lọc tầng, lời hướng dẫn. Tải lười (React.lazy)
// để màn bắt đầu và màn đang làm không phải tải three.js.
import { useEffect, useRef, useState } from "react";
import type { CauKien, Tang } from "../lib/du-an";
import { TrinhXem, type Goc } from "../lib/trinh-xem";

const GOC: [Goc, string][] = [
  ["phoi_canh", "Phối cảnh"],
  ["mat_truoc", "Mặt trước"],
  ["tu_tren", "Từ trên"],
];

const CAM_UNG = typeof window !== "undefined" && window.matchMedia?.("(pointer: coarse)").matches;

type Props = { url: string; phienBan: number; onChon: (c: CauKien | null) => void };

export default function Xem3D({ url, phienBan, onChon }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const xem = useRef<TrinhXem | null>(null);
  const goiLai = useRef(onChon);
  goiLai.current = onChon;
  const [trangThai, setTrangThai] = useState<"tai" | "xong" | "loi">("tai");
  const [loi, setLoi] = useState("");
  const [lan, setLan] = useState(0);
  const [tang, setTang] = useState<Tang[]>([]);
  const [goc, setGoc] = useState<Goc>("phoi_canh");
  const [locTang, setLocTang] = useState<string | null>(null);

  useEffect(() => {
    let huy = false;
    let x: TrinhXem;
    setTrangThai("tai");
    setLocTang(null);
    goiLai.current(null);
    try {
      x = new TrinhXem(host.current!);
    } catch {
      setTrangThai("loi");
      setLoi("Trình duyệt này không bật được WebGL nên không xem 3D được. Bạn vẫn tải được file .glb và .ifc ở cột phải.");
      return;
    }
    xem.current = x;
    x.onChon = (c) => goiLai.current(c);
    x.tai(url).then(
      (t) => {
        if (huy) return;
        setTang(t);
        setTrangThai("xong");
      },
      () => {
        if (huy) return;
        setTrangThai("loi");
        setLoi("Không tải được mô hình 3D của bản này.");
      },
    );
    return () => {
      huy = true;
      x.huy();
      xem.current = null;
    };
  }, [url, lan]);

  const doiGoc = (g: Goc) => {
    setGoc(g);
    xem.current?.datGoc(g);
  };
  const doiTang = (t: string | null) => {
    setLocTang(t);
    xem.current?.locTang(t);
  };

  return (
    <div className="xem-3d" aria-busy={trangThai === "tai"}>
      <div ref={host} className="khung-ve" role="img" aria-label={`Mô hình 3D phiên bản ${phienBan}`} />
      {trangThai === "tai" && (
        <p className="phu-giua" role="status">
          Đang tải mô hình 3D… Lần đầu mở một bản mất vài giây.
        </p>
      )}
      {trangThai === "loi" && (
        <div className="phu-giua" role="alert">
          <p>{loi}</p>
          <button type="button" className="nut nut-nho" onClick={() => setLan(lan + 1)}>
            Thử lại
          </button>
        </div>
      )}
      {trangThai === "xong" && (
        <>
          <div className="xem-3d-tren">
            <div role="group" aria-label="Góc nhìn" className="nhom-goc">
              {GOC.map(([g, ten]) => (
                <button key={g} type="button" aria-pressed={goc === g} onClick={() => doiGoc(g)}>
                  {ten}
                </button>
              ))}
            </div>
            {tang.length > 1 && (
              <div role="group" aria-label="Hiện theo tầng" className="nhom-tang">
                <button type="button" aria-pressed={locTang === null} onClick={() => doiTang(null)}>
                  Cả nhà
                </button>
                {tang.map((t) => (
                  <button key={t.ten} type="button" aria-pressed={locTang === t.ten} onClick={() => doiTang(t.ten)}>
                    {t.ten}
                  </button>
                ))}
              </div>
            )}
          </div>
          <span className="the-goc trai">
            {CAM_UNG
              ? "Vuốt để xoay · chụm hai ngón để phóng to · chạm vào một cấu kiện để xem"
              : "Kéo để xoay · cuộn để phóng to · bấm vào một cấu kiện để xem"}
          </span>
          <span className="the-goc phai">Phiên bản {phienBan}</span>
        </>
      )}
    </div>
  );
}
