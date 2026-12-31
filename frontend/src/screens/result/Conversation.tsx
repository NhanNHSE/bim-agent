// Cột trái màn kết quả: hội thoại với agent và ô sửa bằng lời.
import type { ReactNode, RefObject } from "react";
import { UserMessage } from "../../components/UserMessage";
import { useProjectCommand } from "../../hooks/useProjectCommand";
import { reportTitle } from "../../lib/project/status";
import type { ChatMessage, Project, ProjectResult } from "../../lib/project/types";

function CountChips({ result }: { result: ProjectResult }) {
  return (
    <div className="hang-chip">
      <span className={`nhan ${result.dem.loi ? "nhan-loi" : "nhan-dat"}`}>{result.dem.loi} lỗi</span>
      <span className={`nhan ${result.dem.canh_bao ? "nhan-canh-bao" : "nhan-dat"}`}>
        {result.dem.canh_bao} cảnh báo
      </span>
      {result.tu_quyet > 0 && <span className="nhan nhan-trung">{result.tu_quyet} điều tự quyết</span>}
      {result.chua_kiem && <span className="nhan nhan-chua-kiem">{result.chua_kiem.nhan}</span>}
    </div>
  );
}

function MessageFooter({ msg, children }: { msg: Extract<ChatMessage, { ai: "agent" }>; children?: ReactNode }) {
  const rounds = msg.so_vong ? ` · ${msg.so_vong} vòng` : "";
  return (
    <div className="hang-giua">
      <span className="chu-phu nho">{msg.phien_ban ? `Phiên bản ${msg.phien_ban}${rounds}` : rounds.slice(3)}</span>
      {children}
    </div>
  );
}

export function Conversation({ project, result, onShowRounds }: {
  project: Project;
  result: ProjectResult;
  onShowRounds: () => void;
}) {
  const { sending, error, send } = useProjectCommand(project.ma);
  const lastAgentIndex = result.hoi_thoai.map((msg) => msg.ai).lastIndexOf("agent");
  return (
    <>
      {result.hoi_thoai.map((msg, i) => {
        if (msg.ai === "nguoi") return <UserMessage key={i} description={msg.noi_dung} />;
        if (i !== lastAgentIndex)
          return (
            <section key={i} className="bong-agent" aria-label="Agent trả lời">
              <p>{msg.noi_dung}</p>
              <MessageFooter msg={msg} />
            </section>
          );
        return (
          <section key={i} className="bong-agent" aria-label="Agent báo cáo">
            <h2 className="tieu-de-the">{reportTitle(result)}</h2>
            <CountChips result={result} />
            <p>{msg.noi_dung}</p>
            <button type="button" className="nut-chu" onClick={onShowRounds}>
              Xem agent đã làm gì qua từng vòng
            </button>
            {error && <p className="bao-loi">{error}</p>}
            <MessageFooter msg={msg}>
              {result.hoan_tac && (
                <button
                  type="button"
                  className="nut nut-nho"
                  disabled={sending}
                  onClick={() => send("hoan-tac")}
                  title={`Quay lại bản ${result.hoan_tac.ve_ban}; lưu thành bản mới, không xoá bản nào`}
                >
                  Hoàn tác
                </button>
              )}
            </MessageFooter>
          </section>
        );
      })}
      {lastAgentIndex < 0 && (
        <section className="bong-agent" aria-label="Agent báo cáo">
          <h2 className="tieu-de-the">{reportTitle(result)}</h2>
          <CountChips result={result} />
        </section>
      )}
    </>
  );
}

export function EditByMessage({
  projectId,
  suggestions,
  message,
  setMessage,
  inputRef,
}: {
  projectId: string;
  suggestions: string[];
  message: string;
  setMessage: (s: string) => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
}) {
  const { sending, error, send } = useProjectCommand(projectId);
  return (
    <>
      {suggestions.length > 0 && (
        <div className="goi-y-nhanh">
          <span className="chu-phu nho">Gợi ý sửa nhanh</span>
          <div className="hang-chip">
            {suggestions.map((g) => (
              <button
                key={g}
                type="button"
                className="chip"
                title={g}
                onClick={() => {
                  setMessage(g);
                  inputRef.current?.focus();
                }}
              >
                <span>{g}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <form
        className="o-sua"
        onSubmit={async (e) => {
          e.preventDefault();
          if (await send("nhan", { noi_dung: message })) setMessage("");
        }}
      >
        <label htmlFor="sua-bang-loi">Sửa bằng lời</label>
        <textarea
          id="sua-bang-loi"
          ref={inputRef}
          rows={2}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder="Ví dụ: thêm một cửa sổ ở phòng ngủ 2"
        />
        {error && <p className="bao-loi">{error}</p>}
        <div className="hang-giua">
          <span className="chu-phu nho-hon">Agent sửa rồi tự kiểm tra lại</span>
          <button type="submit" className="nut nut-chinh-nho nut-vua" disabled={!message.trim() || sending}>
            {sending ? "Đang gửi…" : "Gửi"}
          </button>
        </div>
      </form>
    </>
  );
}
