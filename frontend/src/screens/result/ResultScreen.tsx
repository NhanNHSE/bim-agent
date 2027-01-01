// Màn 3: kết quả của bản agent đã giao (bản phác KetQua). Ba cột: hội thoại và sửa bằng lời | 3D, ảnh render,
// báo cáo kiểm tra | cấu kiện đang chọn, lỗi và cảnh báo, file tải về.
import { lazy, Suspense, useRef, useState } from "react";
import ResultTabs, { tabPath } from "../../components/ResultTabs";
import { editRequestText, quickSuggestions } from "../../lib/project/text";
import type { BuildingElement, Project } from "../../lib/project/types";
import { navigate } from "../../router";
import { CheckReport } from "./CheckReport";
import { Conversation, EditByMessage } from "./Conversation";
import { RenderGallery } from "./RenderGallery";
import { Downloads, IssueList, SelectedElement } from "./SidePanels";

const Viewer3D = lazy(() => import("./Viewer3D"));

export default function ResultScreen({ project, tab }: { project: Project; tab: "" | "anh" | "bao-cao" }) {
  const result = project.ket_qua!;
  const [selected, setSelected] = useState<BuildingElement | null>(null);
  const [message, setMessage] = useState("");
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const showRounds = () => navigate(`${tabPath(project.ma, "bao-cao")}#cac-vong`);
  const askAgent = (c: BuildingElement) => {
    setMessage(editRequestText(c));
    inputRef.current?.focus();
  };

  return (
    <div className="man-du-an man-ket-qua">
      <aside className="cot-trai hep" aria-label="Hội thoại với agent">
        <Conversation project={project} result={result} onShowRounds={showRounds} />
        <EditByMessage
          projectId={project.ma}
          suggestions={quickSuggestions(result)}
          message={message}
          setMessage={setMessage}
          inputRef={inputRef}
        />
      </aside>

      <main className="cot-giua" aria-label="Kết quả">
        <ResultTabs projectId={project.ma} tab={tab} />
        {/* trình xem 3D giữ nguyên khi đổi giữa 3D, ảnh và báo cáo (không tải lại, giữ góc nhìn) */}
        <div hidden={tab !== ""}>
          <Suspense fallback={<div className="xem-3d"><p className="phu-giua">Đang tải trình xem 3D…</p></div>}>
            <Viewer3D url={result.mo_hinh_3d} version={result.phien_ban} onSelect={setSelected} />
          </Suspense>
        </div>
        {tab === "anh" && <RenderGallery projectId={project.ma} result={result} />}
        {tab === "bao-cao" && <CheckReport result={result} />}
      </main>

      <aside className="cot-phai hep" aria-label="Thông tin">
        {tab === "" && <SelectedElement projectId={project.ma} element={selected} askAgent={askAgent} />}
        <IssueList title="Lỗi" issues={result.loi} kind="loi" />
        <IssueList title="Cảnh báo" issues={result.canh_bao} kind="canh-bao" />
        <Downloads project={project} result={result} />
        <p className="chu-phu nho-hon mien-tru">
          Kiểm tra quy chuẩn và kết cấu chỉ là sơ bộ. Cần kỹ sư có chứng chỉ kiểm tra trước khi xin phép hay thi công.
        </p>
      </aside>
    </div>
  );
}
