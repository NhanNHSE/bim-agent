// Khung xem một tờ bản vẽ.
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from "react";
import type { DrawingSheet } from "../../lib/project/types";

const ZOOM_LEVELS = [1, 1.5, 2, 3];

/** Một tờ: vừa khung lúc mở; phóng to thì cuộn hoặc kéo chuột để xem chỗ khác. */
export function SheetViewer({ sheet }: { sheet: DrawingSheet }) {
  const frame = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(0);
  const [fitWidth, setFitWidth] = useState(0); // bề rộng ảnh lúc vừa khung (px)
  const [aspect, setAspect] = useState(Math.SQRT2); // rộng / cao của tờ (A3 ngang ≈ √2)
  const [failed, setFailed] = useState(false);
  const center = useRef<[number, number] | null>(null); // tâm nhìn (tỉ lệ) giữ nguyên khi đổi mức phóng
  const panStart = useRef<{ x: number; y: number; l: number; t: number } | null>(null);
  const [panning, setPanning] = useState(false);

  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const measure = () => setFitWidth(Math.max(0, Math.min(el.clientWidth - 32, (el.clientHeight - 32) * aspect)));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [aspect]);

  useLayoutEffect(() => {
    const el = frame.current;
    if (!el || !center.current) return;
    el.scrollLeft = center.current[0] * el.scrollWidth - el.clientWidth / 2;
    el.scrollTop = center.current[1] * el.scrollHeight - el.clientHeight / 2;
    center.current = null;
  }, [zoom]);

  const changeZoom = (m: number) => {
    const el = frame.current;
    if (el && el.scrollWidth > 0)
      center.current = [
        (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth,
        (el.scrollTop + el.clientHeight / 2) / el.scrollHeight,
      ];
    setZoom(Math.max(0, Math.min(ZOOM_LEVELS.length - 1, m)));
  };

  const startPan = (e: PointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== "mouse" || e.button !== 0 || zoom === 0) return;
    const el = e.currentTarget;
    panStart.current = { x: e.clientX, y: e.clientY, l: el.scrollLeft, t: el.scrollTop };
    el.setPointerCapture(e.pointerId);
    setPanning(true);
  };
  const endPan = () => {
    panStart.current = null;
    setPanning(false);
  };
  const pan = (e: PointerEvent<HTMLDivElement>) => {
    const k = panStart.current;
    if (!k) return;
    e.currentTarget.scrollLeft = k.l - (e.clientX - k.x);
    e.currentTarget.scrollTop = k.t - (e.clientY - k.y);
  };

  const zoomed = zoom > 0;
  return (
    <main className="xem-to" aria-label={`Tờ ${sheet.so} · ${sheet.ten}`}>
      <div
        ref={frame}
        className={`khung-to${zoomed ? " dang-phong" : ""}${panning ? " dang-keo" : ""}`}
        tabIndex={zoomed ? 0 : -1}
        aria-label={zoomed ? "Tờ bản vẽ đang phóng to; dùng phím mũi tên hoặc kéo chuột để xem chỗ khác" : undefined}
        onPointerDown={startPan}
        onPointerMove={pan}
        onPointerUp={endPan}
        onPointerCancel={endPan}
      >
        <div className="giay">
          {sheet.anh && !failed ? (
            <img
              src={sheet.anh}
              alt={`${sheet.so} · ${sheet.ten}`}
              draggable={false}
              style={fitWidth ? { width: fitWidth * ZOOM_LEVELS[zoom] } : { maxWidth: "100%" }}
              onLoad={(e) => {
                const i = e.currentTarget;
                if (i.naturalWidth && i.naturalHeight) setAspect(i.naturalWidth / i.naturalHeight);
              }}
              onError={() => setFailed(true)}
            />
          ) : (
            <p className="phu-giua">Không hiện được ảnh tờ này. Tải bản PDF ở bên phải để xem.</p>
          )}
        </div>
      </div>
      <div role="group" aria-label="Phóng to thu nhỏ" className="nhom-phong">
        <button type="button" aria-label="Thu nhỏ" disabled={!zoomed} onClick={() => changeZoom(zoom - 1)}>
          −
        </button>
        <button
          type="button"
          className="muc-phong"
          disabled={!zoomed}
          onClick={() => changeZoom(0)}
          aria-label={zoomed ? `Đang phóng ${ZOOM_LEVELS[zoom] * 100}%, bấm để về vừa khung` : "Đang vừa khung"}
        >
          {zoomed ? `${ZOOM_LEVELS[zoom] * 100}%` : "Vừa khung"}
        </button>
        <button
          type="button"
          aria-label="Phóng to"
          disabled={zoom === ZOOM_LEVELS.length - 1}
          onClick={() => changeZoom(zoom + 1)}
        >
          +
        </button>
      </div>
    </main>
  );
}
