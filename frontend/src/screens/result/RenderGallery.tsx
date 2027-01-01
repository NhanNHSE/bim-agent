// Thẻ "Ảnh render": chọn góc ảnh (phối cảnh, tầm mắt, cắt ngang từng tầng), chọn phía đứng nhìn. Phía nào chưa có ảnh
// thì bấm để render riêng ảnh đó.
import { useState } from "react";
import { useProjectCommand } from "../../hooks/useProjectCommand";
import { downloadName } from "../../lib/project/text";
import type { ProjectResult, RenderShot, RenderView } from "../../lib/project/types";

export function RenderGallery({ projectId, result }: { projectId: string; result: ProjectResult }) {
  const [selected, setSelected] = useState("");
  const [corner, setCorner] = useState("");
  const view = result.anh_render.find((v) => v.goc === selected) ?? result.anh_render[0];
  if (!view)
    return (
      <p className="trong the">
        {result.dang_xuat ? "Đang render ảnh, xong sẽ hiện ở đây." : "Bản này chưa có ảnh render."}
      </p>
    );
  const shot = view.huong.find((h) => h.ma === corner) ?? view.huong[0];
  return (
    <div className="cot-anh">
      {view.huong.length > 1 && (
        <div className="hang-giua-trai">
          <span className="chu-phu nho" id="nhin-tu">Nhìn từ</span>
          <div className="nhom-goc" role="group" aria-labelledby="nhin-tu">
            {view.huong.map((h) => (
              <button
                key={h.ma}
                type="button"
                aria-pressed={h === shot}
                className={h.url ? undefined : "chua-co"}
                title={h.url ? undefined : "Chưa có ảnh từ phía này"}
                onClick={() => setCorner(h.ma)}
              >
                {h.ten}
              </button>
            ))}
          </div>
        </div>
      )}
      <LargeImage key={`${view.goc}-${shot?.ma}`} {...{ projectId, result, view, shot }} />
      {result.anh_render.length > 1 && (
        <div className="luoi-anh" role="group" aria-label="Chọn ảnh">
          {result.anh_render.map((v) => (
            <button
              key={v.goc}
              type="button"
              className="the-anh"
              aria-pressed={v === view}
              onClick={() => {
                setSelected(v.goc);
                setCorner(""); // ảnh nhỏ là ảnh từ phía mặc định: bấm vào thì thấy đúng ảnh đó
              }}
            >
              <Thumbnail view={v} />
              <span className="tieu-de-buoc">{v.ten}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

const isDefault = (view: RenderView, shot?: RenderShot) => shot === view.huong[0];

function Thumbnail({ view }: { view: RenderView }) {
  const url = view.huong[0]?.url ?? view.nhe;
  if (url) return <img src={url} alt="" />;
  return <span className="o-trong">{view.huong[0]?.dang_render ? "Đang render…" : "Chưa có ảnh"}</span>;
}

function LargeImage({ projectId, result, view, shot }: {
  projectId: string;
  result: ProjectResult;
  view: RenderView;
  shot?: RenderShot;
}) {
  const { sending, error, send } = useProjectCommand(projectId);
  const full = shot?.url ?? null;
  const preview = !full && isDefault(view, shot) ? view.nhe : null;
  const url = full ?? preview;
  const title = shot && !isDefault(view, shot) ? `${view.ten}, nhìn từ phía ${shot.ten.toLowerCase()}` : view.ten;
  const problem = error ?? shot?.loi;
  const render = () => send("render", { phien_ban: result.phien_ban, goc: view.goc, huong: shot?.ma });
  const button = (label: string, className: string) => (
    <button type="button" className={`nut ${className}`} disabled={sending} onClick={render}>
      {label}
    </button>
  );

  return (
    <>
      <figure className="anh-lon">
        {url ? (
          <a href={url} target="_blank" rel="noreferrer" title="Mở ảnh cỡ đầy đủ">
            <img src={url} alt={`${title}, phiên bản ${result.phien_ban}`} />
          </a>
        ) : (
          <div className="khung-trong">
            {shot?.dang_render ? null : (
              <>
                <p>Chưa có ảnh {isDefault(view, shot) ? "này" : "nhìn từ phía này"}.</p>
                {button("Render ảnh này", "nut-chinh-nho nut-vua")}
                <p className="chu-phu nho">Mất chừng 20 giây.</p>
              </>
            )}
          </div>
        )}
        {shot?.dang_render && (
          <p className="dang-chup" role="status">
            Đang render ảnh này, chừng 20 giây…
          </p>
        )}
        <figcaption className="the-goc trai">
          {preview ? `${title} · ảnh xem trước nhẹ` : `${title} · phiên bản ${result.phien_ban}`}
        </figcaption>
      </figure>
      {problem && <p className="bao-loi" role="alert">{problem}</p>}
      <div className="hang-giua-trai">
        <p className="chu-phu nho gian">{caption(view, preview !== null, result.dang_xuat)}</p>
        {full && (
          <a className="nut nut-nho" href={full} download={downloadName(full, projectId)}>
            Tải ảnh này
          </a>
        )}
        {shot && url && !shot.dang_render && button(full ? "Render lại" : "Render ảnh đầy đủ", "nut-nho")}
      </div>
    </>
  );
}

function caption(view: RenderView, preview: boolean, exporting: boolean): string {
  if (preview)
    return exporting
      ? "Đang render ảnh đầy đủ cùng bản vẽ; xong sẽ thay ảnh này."
      : "Ảnh nhẹ agent render để tự chấm.";
  if (view.goc.startsWith("cat_")) return ["Cắt ngang ở độ cao 1,35 m trên sàn.", view.ghi_chu].join(" ").trim();
  return "Ảnh render tự động khi xuất file, cùng lúc với bản vẽ và bảng khối lượng.";
}
