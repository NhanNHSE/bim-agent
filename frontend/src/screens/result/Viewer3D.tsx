// Khung xem 3D ở màn kết quả: trình xem three.js + nút góc nhìn, lọc tầng, lời hướng dẫn. Tải lười (React.lazy)
// để màn bắt đầu và màn đang làm không phải tải three.js.
import { useEffect, useRef, useState } from "react";
import type { BuildingElement, Tang } from "../../lib/project/types";
import { ModelViewer, type ViewAngle } from "../../lib/viewer3d";

const VIEWS: [ViewAngle, string][] = [
  ["phoi_canh", "Phối cảnh"],
  ["mat_truoc", "Mặt trước"],
  ["tu_tren", "Từ trên"],
];

const TOUCH = typeof window !== "undefined" && window.matchMedia?.("(pointer: coarse)").matches;
type Props = { url: string; version: number; onSelect: (c: BuildingElement | null) => void };

export default function Viewer3D({ url, version, onSelect }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const viewer = useRef<ModelViewer | null>(null);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;
  const [status, setStatus] = useState<"tai" | "xong" | "loi">("tai");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [storeys, setStoreys] = useState<Tang[]>([]);
  const [view, setView] = useState<ViewAngle>("phoi_canh");
  const [shownStorey, setShownStorey] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let viewer3d: ModelViewer;
    setStatus("tai");
    setShownStorey(null);
    onSelectRef.current(null);
    try {
      viewer3d = new ModelViewer(host.current!);
    } catch {
      setStatus("loi");
      setError(
        "Trình duyệt này không bật được WebGL nên không xem 3D được. Bạn vẫn tải được file .glb và .ifc ở cột phải.",
      );
      return;
    }
    viewer.current = viewer3d;
    viewer3d.onSelect = (c) => onSelectRef.current(c);
    viewer3d.load(url).then(
      (t) => {
        if (cancelled) return;
        setStoreys(t);
        setStatus("xong");
      },
      () => {
        if (cancelled) return;
        setStatus("loi");
        setError("Không tải được mô hình 3D của bản này.");
      },
    );
    return () => {
      cancelled = true;
      viewer3d.dispose();
      viewer.current = null;
    };
  }, [url, attempt]);

  const changeView = (g: ViewAngle) => {
    setView(g);
    viewer.current?.setView(g);
  };
  const changeStorey = (t: string | null) => {
    setShownStorey(t);
    viewer.current?.showStorey(t);
  };

  return (
    <div className="xem-3d" aria-busy={status === "tai"}>
      <div ref={host} className="khung-ve" role="img" aria-label={`Mô hình 3D phiên bản ${version}`} />
      {status === "tai" && (
        <p className="phu-giua" role="status">
          Đang tải mô hình 3D… Lần đầu mở một bản mất vài giây.
        </p>
      )}
      {status === "loi" && (
        <div className="phu-giua" role="alert">
          <p>{error}</p>
          <button type="button" className="nut nut-nho" onClick={() => setAttempt(attempt + 1)}>
            Thử lại
          </button>
        </div>
      )}
      {status === "xong" && (
        <>
          <div className="xem-3d-tren">
            <div role="group" aria-label="Góc nhìn" className="nhom-goc">
              {VIEWS.map(([g, label]) => (
                <button key={g} type="button" aria-pressed={view === g} onClick={() => changeView(g)}>
                  {label}
                </button>
              ))}
            </div>
            {storeys.length > 1 && (
              <div role="group" aria-label="Hiện theo tầng" className="nhom-tang">
                <button type="button" aria-pressed={shownStorey === null} onClick={() => changeStorey(null)}>
                  Cả nhà
                </button>
                {storeys.map((t) => (
                  <button
                    key={t.ten}
                    type="button"
                    aria-pressed={shownStorey === t.ten}
                    onClick={() => changeStorey(t.ten)}
                  >
                    {t.ten}
                  </button>
                ))}
              </div>
            )}
          </div>
          <span className="the-goc trai">
            {TOUCH
              ? "Vuốt để xoay · chụm hai ngón để phóng to · chạm vào một cấu kiện để xem"
              : "Kéo để xoay · cuộn để phóng to · bấm vào một cấu kiện để xem"}
          </span>
          <span className="the-goc phai">Phiên bản {version}</span>
        </>
      )}
    </div>
  );
}
