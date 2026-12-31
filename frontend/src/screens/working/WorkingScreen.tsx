// Màn 2: theo dõi agent từng bước (bản phác DangLam). Cũng dùng khi agent tạm dừng, gặp lỗi hoặc đã xong.
import { versionCode } from "../../lib/format";
import { useState, type ReactNode } from "react";
import { UserMessage } from "../../components/UserMessage";
import { useProjectCommand } from "../../hooks/useProjectCommand";
import { isAgentRunning, isOpenedDesign, lastDesignJob } from "../../lib/project/status";
import { splitAssumption } from "../../lib/project/text";
import type { Project } from "../../lib/project/types";
import { Issues } from "./Issues";
import { Preview } from "./Preview";
import { StepList } from "./StepList";

const PAUSE_REASONS: Record<string, string> = {
  het_luot: "hết lượt gọi AI trong ngày của gói miễn phí",
  loi_ai: "gọi AI bị lỗi",
};

function StatusNotice({ project }: { project: Project }): ReactNode {
  const lastJob = lastDesignJob(project);
  if (project.trang_thai === "tam_dung" && isOpenedDesign(project))
    return (
      <p className="luu-y" role="status">
        Đang dựng thì dừng. Bản thiết kế vẫn còn; bấm “Chạy tiếp” để dựng lại.
      </p>
    );
  if (project.trang_thai === "tam_dung") {
    const reason = project.tam_dung ? PAUSE_REASONS[project.tam_dung.ly_do] : null;
    return (
      <p className="luu-y" role="status">
        Agent tạm dừng{reason ? `: ${reason}` : ""}. Mọi bước đã làm đều được lưu; bấm “Chạy tiếp” để làm tiếp từ chỗ
        đang dở.
      </p>
    );
  }
  if (project.trang_thai === "loi")
    return (
      <p className="bao-loi" role="alert">
        {lastJob?.thong_diep ?? "Agent gặp lỗi."}
      </p>
    );
  if (project.trang_thai === "xong") {
    const end = project.ket_thuc;
    const text =
      end?.ly_do === "dat"
        ? `Agent đã xong: bản ${versionCode(end.phien_ban!)} đạt mọi luật. ${end.tom_tat ?? ""}`.trim()
        : end?.ly_do === "dung"
          ? "Đã dừng theo yêu cầu của bạn. Nhắn cho agent nếu muốn làm tiếp."
          : `Agent đã dừng: ${end?.chi_tiet ?? project.nhan}.`;
    return (
      <p className={end?.ly_do === "dat" ? "bao-xong" : "luu-y"} role="status">
        {text}
      </p>
    );
  }
  return null;
}

function AgentDecisions({ project }: { project: Project }) {
  const decisions = project.gia_dinh.length ? project.gia_dinh : (project.yeu_cau.tu_quyet ?? []);
  return (
    <section className="the khoi">
      <h2>Agent đã tự quyết</h2>
      <p className="chu-phu nho">Mô tả không nói tới những điều này. Bạn sửa được bất cứ lúc nào.</p>
      {decisions.length === 0 ? (
        <p className="chu-phu nho">Chưa có. Agent ghi lại ở bước hiểu mô tả.</p>
      ) : (
        <dl className="bang-gia-dinh">
          {decisions.map((s, i) => {
            const [k, v] = splitAssumption(s);
            return (
              <div key={i} className={k ? undefined : "ca-dong"}>
                {k && <dt>{k}</dt>}
                <dd>{v}</dd>
              </div>
            );
          })}
        </dl>
      )}
      {(project.yeu_cau.chua_dung_duoc?.length ?? 0) > 0 && (
        <p className="luu-y">
          Thư viện chưa dựng được: {project.yeu_cau.chua_dung_duoc!.join("; ")}. Mô hình sẽ thiếu những phần này.
        </p>
      )}
    </section>
  );
}

function AgentMessageForm({ projectId, label, hint }: { projectId: string; label: string; hint: string }) {
  const [message, setMessage] = useState("");
  const { sending, error, send } = useProjectCommand(projectId);
  return (
    <form
      className="truong"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await send("nhan", { noi_dung: message })) setMessage("");
      }}
    >
      <label htmlFor="nhan-agent">{label}</label>
      <textarea
        id="nhan-agent"
        rows={3}
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        placeholder={hint}
      />
      {error && <p className="bao-loi">{error}</p>}
      <button type="submit" className="nut nut-chinh-nho" disabled={!message.trim() || sending}>
        {sending ? "Đang gửi…" : "Gửi cho agent"}
      </button>
    </form>
  );
}

export default function WorkingScreen({ project }: { project: Project }) {
  const working = project.trang_thai === "dang_lam";
  const { sending, error, send } = useProjectCommand(project.ma);
  const withoutAI = isOpenedDesign(project);

  return (
    <div className="man-du-an man-dang-lam">
      <aside className="cot-trai" aria-label="Hội thoại với agent">
        <UserMessage description={project.mo_ta} />
        <section className="the khoi">
          <div className="hang-giua">
            <h2>{withoutAI ? "Dựng bản có sẵn" : working ? "Agent đang làm" : "Các bước agent đã làm"}</h2>
            {project.vong > 0 && (
              <span className="chu-phu nho">
                Vòng {project.vong} / {project.vong_toi_da}
              </span>
            )}
          </div>
          <StepList steps={project.buoc} />
          {error && <p className="bao-loi">{error}</p>}
          <div className="hang">
            {isAgentRunning(project) && (
              <button type="button" className="nut nut-do" disabled={sending} onClick={() => send("dung")}>
                {withoutAI ? "Dừng" : "Dừng agent"}
              </button>
            )}
            {(project.trang_thai === "tam_dung" || project.trang_thai === "loi") && (
              <button type="button" className="nut nut-chinh-nho" disabled={sending} onClick={() => send("chay-tiep")}>
                Chạy tiếp
              </button>
            )}
          </div>
        </section>
        {project.trang_thai === "xong" && (
          <section className="the khoi">
            <AgentMessageForm
              projectId={project.ma}
              label="Muốn sửa gì? Nhắn bằng lời"
              hint="Ví dụ: thêm một phòng làm việc ở tầng 2, đổi mái sang ngói xám."
            />
          </section>
        )}
      </aside>

      <main className="cot-giua" aria-label="Xem trước mô hình">
        <StatusNotice project={project} />
        <Preview project={project} working={working} />
        <p className="chu-phu nho">
          Mỗi lúc chỉ chạy một việc nặng để máy không quá tải. Bạn có thể đóng trang; việc vẫn chạy trên máy, mở lại là
          thấy tiếp.
        </p>
      </main>

      <aside className="cot-phai" aria-label="Giả định và vấn đề">
        {!withoutAI && <AgentDecisions project={project} />}
        <Issues rounds={project.van_de} working={working} />
      </aside>
    </div>
  );
}
