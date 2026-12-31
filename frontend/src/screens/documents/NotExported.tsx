// Bản này chưa có bản vẽ / bảng khối lượng: đang xuất, xuất lỗi hay chưa xuất.
import { lastExportJob } from "../../lib/project/status";
import type { Project, ProjectResult } from "../../lib/project/types";

/** Bản này chưa có bản vẽ / bảng khối lượng: đang xuất, xuất lỗi hay chưa xuất. */
export function NotExported({ project, result, what }: { project: Project; result: ProjectResult; what: string }) {
  const exportJob = lastExportJob(project);
  return (
    <section className="the khoi chua-xuat">
      <h2>{what} của phiên bản {result.phien_ban} chưa có</h2>
      {result.dang_xuat ? (
        <p className="dang-xuat" role="status">
          Đang xuất bản vẽ, bảng khối lượng và ảnh render, mất vài phút. Xong sẽ tự hiện ở đây.
        </p>
      ) : exportJob?.trang_thai === "loi" ? (
        <p className="bao-loi">Xuất file gặp lỗi: {exportJob.thong_diep ?? "không rõ"}</p>
      ) : (
        <p className="chu-phu">Bản vẽ, bảng khối lượng và chi phí có sau khi xuất file từ mô hình.</p>
      )}
    </section>
  );
}
