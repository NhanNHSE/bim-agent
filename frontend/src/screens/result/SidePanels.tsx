// Cột phải màn kết quả: cấu kiện đang chọn, lỗi và cảnh báo, file tải về.
import { lastExportJob } from "../../lib/project/status";
import { useState } from "react";
import { capitalize, lowerCase, upperCase } from "../../lib/format";
import { downloadName } from "../../lib/project/text";
import type { BuildingElement, OpenIssue, Project, ProjectResult } from "../../lib/project/types";
import { Link } from "../../router";

export function SelectedElement({ projectId, element, askAgent }: {
  projectId: string;
  element: BuildingElement | null;
  askAgent: (element: BuildingElement) => void;
}) {
  if (!element)
    return (
      <section className="the khoi">
        <span className="nhan-muc">ĐANG CHỌN</span>
        <p className="chu-phu nho">Bấm vào một cấu kiện trong hình 3D để xem thông số và nhờ agent sửa riêng nó.</p>
      </section>
    );
  const rows: [string, string][] = [
    ...element.thong_so,
    ...(element.vat_lieu ? ([["Vật liệu", element.vat_lieu]] as [string, string][]) : []),
  ];
  return (
    <section className="the khoi" aria-live="polite">
      <div className="dau-chon">
        <span className="nhan-muc">ĐANG CHỌN</span>
        <h2 className="tieu-de-chon">{element.ten}</h2>
        <span className="chu-phu nho">
          {[element.loai, element.tang, element.id].filter(Boolean).join(" · ")}
        </span>
      </div>
      {rows.length > 0 && (
        <dl className="bang-gia-dinh">
          {rows.map(([result, v]) => (
            <div key={result}>
              <dt>{result}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      )}
      <div className="hang-nut">
        <button type="button" className="nut nut-nho" onClick={() => askAgent(element)}>
          Nhờ agent sửa {element.loai ? lowerCase(element.loai) : "cấu kiện"} này
        </button>
        <Link href={`/du-an/${projectId}/chuyen-sau?chon=${encodeURIComponent(element.id)}`} className="nut nut-nho">
          Sửa thông số
        </Link>
      </div>
    </section>
  );
}

export function IssueList({ title, issues, kind }: { title: string; issues: OpenIssue[]; kind: "loi" | "canh-bao" }) {
  const [showAll, setShowAll] = useState(false);
  if (issues.length === 0) return null;
  const shown = showAll ? issues : issues.slice(0, 4);
  return (
    <section className="the khoi">
      <h2>
        {title} ({issues.length})
      </h2>
      {shown.map((v, i) => (
        <article key={i} className={`van-de van-de-${kind}`}>
          <span className="loai-van-de">{upperCase(v.nhom_ten)}</span>
          <span className="chi-tiet-van-de">
            {capitalize(v.noi_dung)}
            {v.doi_tuong.length > 0 && ` (ở ${v.doi_tuong.slice(0, 4).join(", ")})`}
          </span>
        </article>
      ))}
      {issues.length > shown.length && (
        <button type="button" className="nut-chu" onClick={() => setShowAll(true)}>
          Xem thêm {issues.length - shown.length}
        </button>
      )}
    </section>
  );
}

export function Downloads({ project, result }: { project: Project; result: ProjectResult }) {
  const exportJob = lastExportJob(project);
  return (
    <section className="the khoi">
      <h2>Tải về</h2>
      <div className="luoi-tai">
        {result.tai_ve.map((f) => (
          <a key={f.url} className="o-tai" href={f.url} download={downloadName(f.url, project.ma)}>
            <span className="tieu-de-buoc">{f.ten}</span>
            <span className="chu-phu nho-hon">{f.dinh_dang}</span>
          </a>
        ))}
      </div>
      {result.dang_xuat ? (
        <p className="dang-xuat" role="status">
          Đang xuất bản vẽ, bảng khối lượng và ảnh render, mất vài phút…
        </p>
      ) : !result.da_xuat && exportJob?.trang_thai === "loi" ? (
        <p className="bao-loi">Xuất file gặp lỗi: {exportJob.thong_diep ?? "không rõ"}</p>
      ) : null}
      <span className="chu-phu nho-hon">
        Mọi file đều thuộc phiên bản {result.phien_ban}; bản vẽ và khối lượng xuất từ chính mô hình IFC này.
      </span>
    </section>
  );
}
