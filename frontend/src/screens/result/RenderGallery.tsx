// Thẻ "Ảnh render".
import { useState } from "react";
import type { ProjectResult } from "../../lib/project/types";

export function RenderGallery({ result }: { result: ProjectResult }) {
  const [selected, setSelected] = useState(0);
  if (result.anh_render.length === 0)
    return (
      <p className="trong the">
        {result.dang_xuat ? "Đang render ảnh, xong sẽ hiện ở đây." : "Bản này chưa có ảnh render."}
      </p>
    );
  const image = result.anh_render[Math.min(selected, result.anh_render.length - 1)];
  return (
    <div className="cot-anh">
      <figure className="anh-lon">
        <img src={image.url} alt={`${image.ten}, phiên bản ${result.phien_ban}`} />
        <figcaption className="the-goc trai">
          {image.nhe ? `${image.ten} · ảnh agent dùng để tự chấm` : `${image.ten} · phiên bản ${result.phien_ban}`}
        </figcaption>
      </figure>
      {result.anh_render.length > 1 && (
        <div className="luoi-anh" role="group" aria-label="Chọn ảnh">
          {result.anh_render.map((r, i) => (
            <button
              key={r.goc}
              type="button"
              className="the-anh"
              aria-pressed={i === selected}
              onClick={() => setSelected(i)}
            >
              <img src={r.url} alt="" />
              <span className="tieu-de-buoc">{r.ten}</span>
            </button>
          ))}
        </div>
      )}
      <p className="chu-phu nho">
        {image.nhe
          ? result.dang_xuat
            ? "Đang render ảnh đầy đủ (phối cảnh 3/4 và tầm mắt người) cùng bản vẽ; xong sẽ thay ảnh này."
            : "Ảnh đầy đủ được render khi xuất file."
          : "Ảnh render tự động khi xuất file, cùng lúc với bản vẽ và bảng khối lượng."}
      </p>
    </div>
  );
}
