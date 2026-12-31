// Một dự án ở /du-an/<mã>: chọn màn theo trạng thái (đang làm / hỏi lại / kết quả), cập nhật trực tiếp qua SSE.
import { Header } from "../components/Header";
import { NotFound } from "../components/NotFound";
import { useProject } from "../hooks/useProject";
import { headerLabel, parseTab, pickScreen } from "../lib/project/status";
import type { Project } from "../lib/project/types";
import { Link } from "../router";
import DocumentsScreen from "./documents/DocumentsScreen";
import EditorScreen from "./editor/EditorScreen";
import QuestionScreen from "./QuestionScreen";
import ResultScreen from "./result/ResultScreen";
import WorkingScreen from "./working/WorkingScreen";

/** Công tắc "Chế độ chuyên sâu" ở đầu trang (bản phác): bật là sang màn 5, tắt là về hình 3D. */
function EditorToggle({ projectId, on }: { projectId: string; on: boolean }) {
  return (
    <Link
      href={on ? `/du-an/${projectId}` : `/du-an/${projectId}/chuyen-sau`}
      className="cong-tac"
      aria-label={on ? "Chế độ chuyên sâu đang bật. Bấm để về kết quả" : "Chế độ chuyên sâu đang tắt. Bấm để bật"}
    >
      <span className={`nen-cong-tac${on ? " bat" : ""}`} aria-hidden="true">
        <span />
      </span>
      Chế độ chuyên sâu
    </Link>
  );
}

function badgeKind(project: Project): string {
  if (project.trang_thai === "dang_lam") return "dang";
  if (project.trang_thai === "hoi_lai" || project.trang_thai === "tam_dung") return "canh-bao";
  return project.muc.replace("_", "-");
}

export default function ProjectScreen({ projectId, tabParam }: { projectId: string; tabParam?: string }) {
  const { project, error, disconnected } = useProject(projectId);
  const path = `/du-an/${projectId}`;
  const tab = parseTab(tabParam);

  if (tab === null) {
    return (
      <>
        <Header path={path} />
        <NotFound />
      </>
    );
  }

  if (error) {
    return (
      <>
        <Header path={path} />
        <NotFound title="Không mở được dự án" detail={error} />
      </>
    );
  }
  if (!project) {
    return (
      <>
        <Header path={path} project={{ title: "Đang tải…" }} />
        <main className="trang-giua" aria-busy="true">
          <p className="chu-phu">Đang tải dự án…</p>
        </main>
      </>
    );
  }
  const screen = pickScreen(project);
  const editing = screen === "ket_qua" && tab === "chuyen-sau";
  const hasDraft = editing && project.nhap;
  const label = hasDraft
    ? `Phiên bản ${project.ket_qua!.phien_ban} · có thay đổi chưa kiểm tra`
    : screen === "ket_qua"
      ? `${project.nhan} · phiên bản ${project.ket_qua!.phien_ban}`
      : headerLabel(project);
  const right =
    screen === "ket_qua" ? (
      <>
        <EditorToggle projectId={projectId} on={editing} />
        {!editing && (
          <Link href="/" className="nut nut-nho">
            Dự án mới
          </Link>
        )}
      </>
    ) : undefined;
  return (
    <>
      <title>{`${project.tieu_de} · BIM Agent`}</title>
      <Header
        path={path}
        project={{ title: project.tieu_de, label, kind: hasDraft ? "canh-bao" : badgeKind(project), right }}
      />
      {disconnected && (
        <p className="bao-loi bang-mat-ket-noi" role="status">
          Mất kết nối với máy chủ, đang thử lại… Việc của agent vẫn chạy tiếp trên máy.
        </p>
      )}
      {screen === "hoi_lai" ? (
        <QuestionScreen project={project} />
      ) : screen !== "ket_qua" ? (
        <WorkingScreen project={project} />
      ) : tab === "chuyen-sau" ? (
        <EditorScreen project={project} />
      ) : tab === "ban-ve" || tab === "khoi-luong" ? (
        <DocumentsScreen project={project} tab={tab} />
      ) : (
        <ResultScreen project={project} tab={tab} />
      )}
    </>
  );
}
