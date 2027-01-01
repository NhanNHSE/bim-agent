// Màn 5: chế độ chuyên sâu (bản phác ChuyenSau). Cây bản thiết kế | mặt bằng kéo thả, sửa thông số (bản nháp, kiểm tra
// nhanh tức thì, xem dạng mã, dựng lại) và nhật ký công cụ | lịch sử phiên bản và cài đặt agent.
import { useRef } from "react";
import type { Project } from "../../lib/project/types";
import { AgentLog } from "./AgentLog";
import { AgentSettings } from "./AgentSettings";
import { DesignTree } from "./DesignTree";
import { ItemPanel } from "./ItemPanel";
import { PlanEditor } from "./PlanEditor";
import { useEditor } from "./useEditor";
import { VersionHistory } from "./VersionHistory";

export default function EditorScreen({ project }: { project: Project }) {
  const {
    form,
    data,
    design,
    selected,
    viewedStorey,
    error,
    note,
    showNote,
    save,
    undo,
    discardDraft,
    selectItem,
  } = useEditor(project);
  const formRef = useRef<HTMLDivElement>(null);

  if (error && !data) return <p className="bao-loi" style={{ margin: 16 }}>{error}</p>;
  if (!data || !form) {
    return (
      <main className="trang-giua" aria-busy="true">
        <p className="chu-phu">Đang mở chế độ chuyên sâu…</p>
      </main>
    );
  }
  const state = data.thiet_ke;
  if (!design || !selected) {
    return (
      <main className="trang-giua">
        <p className="chu-phu">{state.khoa ?? "Chưa có bản nào dựng xong để sửa."}</p>
      </main>
    );
  }

  const onSelect = (key: string) => {
    selectItem(key);
    // điện thoại: cây ở trên, ô sửa ở dưới; đưa ô sửa vào tầm nhìn
    if (window.matchMedia("(max-width: 900px)").matches)
      formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="man-chuyen-sau">
      <nav className="the cay" aria-label="Cấu trúc bản thiết kế">
        <span className="dau-cay">Bản thiết kế · phiên bản {state.phien_ban}</span>
        <DesignTree projectId={project.ma} design={design} form={form} selected={selected} onSelect={onSelect} />
      </nav>
      <main className="cot-giua" aria-label="Chỉnh thông số" ref={formRef}>
        {error && <p className="bao-loi">{error}</p>}
        {viewedStorey && (
          <PlanEditor
            key={`mat-bang-${viewedStorey}`}
            design={design}
            tang={viewedStorey}
            selected={selected}
            locked={!!state.khoa}
            save={save}
            onSelect={onSelect}
            undo={undo}
            newIssueCount={state.nhap ? (state.kiem_tra?.moi.length ?? 0) : 0}
          />
        )}
        <ItemPanel
          key={selected}
          itemKey={selected}
          state={state}
          form={form}
          save={save}
          note={note}
          onNote={showNote}
          projectId={project.ma}
          onDiscard={discardDraft}
        />
        <AgentLog turns={data.nhat_ky} />
      </main>
      <aside className="cot-phai" aria-label="Lịch sử và cài đặt">
        <VersionHistory projectId={project.ma} versions={data.lich_su} state={state} />
        <AgentSettings />
        <p className="chu-phu nho-hon mien-tru">
          Kiểm tra nhanh chỉ đọc bản thiết kế; các luật đọc trên mô hình IFC chạy khi dựng lại. Kiểm tra quy chuẩn và
          kết cấu chỉ là sơ bộ, cần kỹ sư có chứng chỉ kiểm tra.
        </p>
      </aside>
    </div>
  );
}
