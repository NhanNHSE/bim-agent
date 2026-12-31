// Thẻ "Bản vẽ 2D": danh sách tờ, xem một tờ, tải về.
import { useState } from "react";
import { tabPath } from "../../components/ResultTabs";
import { formatMoney } from "../../lib/format";
import { downloadName } from "../../lib/project/text";
import type { Project, ProjectResult } from "../../lib/project/types";
import { Link } from "../../router";
import { NotExported } from "./NotExported";
import { SheetViewer } from "./SheetViewer";

export function Drawings({ project, result }: { project: Project; result: ProjectResult }) {
  const [selected, setSelected] = useState(0);
  const drawings = result.ban_ve;
  if (!drawings || drawings.to.length === 0) return <NotExported project={project} result={result} what="Bản vẽ" />;
  const sheet = drawings.to[Math.min(selected, drawings.to.length - 1)];
  return (
    <div className="ba-vung">
      <nav aria-label="Danh sách tờ bản vẽ" className="the ds-to">
        <span className="chu-phu nho dau-ds">Bộ bản vẽ · {drawings.to.length} tờ</span>
        {drawings.to.map((t, i) => (
          <button
            key={t.so}
            type="button"
            className="o-to"
            aria-current={t === sheet ? "true" : undefined}
            onClick={() => setSelected(i)}
          >
            <span className="so-to">{t.so}</span>
            <span className="ten-to">{t.ten}</span>
          </button>
        ))}
      </nav>

      <SheetViewer key={`${result.phien_ban}-${sheet.so}`} sheet={sheet} />

      <aside className="cot-phai hep" aria-label="Thông tin tờ bản vẽ">
        <section className="the khoi">
          <h2>
            {sheet.so} · {sheet.ten}
          </h2>
          <dl className="bang-gia-dinh">
            <div>
              <dt>Tỉ lệ</dt>
              <dd>{sheet.ti_le ? `1:${sheet.ti_le}` : "Bảng, không theo tỉ lệ"}</dd>
            </div>
            <div>
              <dt>Khổ giấy</dt>
              <dd>{drawings.kho}</dd>
            </div>
            <div>
              <dt>Sinh từ</dt>
              <dd>
                Phiên bản {result.phien_ban}
                {drawings.ngay && `, ${drawings.ngay}`}
              </dd>
            </div>
          </dl>
          <div className="hang-nut">
            {sheet.pdf && (
              <a className="nut nut-chinh-nho nut-vua" href={sheet.pdf} download={downloadName(sheet.pdf, project.ma)}>
                Tải tờ này (PDF)
              </a>
            )}
            {sheet.dxf && (
              <a
                className="nut nut-vua"
                href={sheet.dxf}
                download={downloadName(sheet.dxf, project.ma)}
                aria-label="Tải tờ này (DXF)"
              >
                DXF
              </a>
            )}
          </div>
          <div className="hang-nut">
            {drawings.pdf && (
              <a className="nut nut-vua" href={drawings.pdf} download={downloadName(drawings.pdf, project.ma)}>
                Tải cả bộ {drawings.to.length} tờ (PDF)
              </a>
            )}
            {drawings.dxf && (
              <a
                className="nut nut-vua"
                href={drawings.dxf}
                download={downloadName(drawings.dxf, project.ma)}
                aria-label="Tải cả bộ (DXF)"
              >
                DXF
              </a>
            )}
          </div>
        </section>
        <section className="the khoi">
          <h2>Bản vẽ được sinh tự động</h2>
          <p className="nho chu-dam">
            Mọi tờ đều cắt ra từ mô hình 3D. Sửa mô hình thì cả bộ bản vẽ, khối lượng và chi phí cập nhật theo. Không
            sửa tay trên bản vẽ.
          </p>
        </section>
        {result.chi_phi && (
          <section className="the khoi tom-tat-chi-phi">
            <span className="chu-phu nho">Chi phí ước tính</span>
            <span className="so-lon">{formatMoney(result.chi_phi.tong)}</span>
            <span className="chu-phu nho-hon">Phần thô, hoàn thiện cơ bản và hạng mục bạn tự thêm. Ước tính, không thay dự toán.</span>
            <Link href={tabPath(project.ma, "khoi-luong")} className="nho">
              Xem bảng khối lượng
            </Link>
          </section>
        )}
      </aside>
    </div>
  );
}
