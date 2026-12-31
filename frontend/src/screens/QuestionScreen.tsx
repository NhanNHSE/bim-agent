// Màn 6: agent dừng lại hỏi vì mô tả có chỗ mâu thuẫn (bản phác HoiLai). Chọn cách xử lý cho từng chỗ hoặc viết lại
// mô tả; gửi xong agent làm tiếp, trang tự chuyển sang màn đang làm.
import { upperCase } from "../lib/format";
import { useState } from "react";
import { errorText, projectApi, sendJson } from "../api";
import { UserMessage } from "../components/UserMessage";
import { composeAnswer, splitAssumption, splitOption } from "../lib/project/text";
import type { Project } from "../lib/project/types";

export default function QuestionScreen({ project }: { project: Project }) {
  const total = project.mau_thuan.length;
  const [choices, setChoices] = useState<(number | null)[]>(() => project.mau_thuan.map(() => null));
  const [editingDescription, setEditingDescription] = useState(false);
  const [description, setDescription] = useState(project.mo_ta);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chosenCount = choices.filter((c) => c !== null).length;
  const complete = total > 0 && chosenCount === total;

  const send = async (path: string, data: unknown) => {
    setSending(true);
    setError(null);
    try {
      await sendJson(projectApi(project.ma, path), data);
    } catch (e) {
      setError(errorText(e));
      setSending(false);
    }
    // Thành công: máy chủ gửi trạng thái mới qua SSE, trang tự chuyển sang màn đang làm.
  };

  const understood = project.yeu_cau.yeu_cau ?? [];
  const decisions = project.yeu_cau.tu_quyet ?? [];

  return (
    <div className="man-du-an">
      <aside className="cot-trai hep" aria-label="Hội thoại với agent">
        {editingDescription ? (
          <form
            className="the khoi truong"
            onSubmit={(e) => {
              e.preventDefault();
              send("mo-ta", { mo_ta: description });
            }}
          >
            <label htmlFor="mo-ta-moi">Viết lại mô tả</label>
            <textarea id="mo-ta-moi" rows={10} value={description} onChange={(e) => setDescription(e.target.value)} />
            <div className="hang">
              <button type="submit" className="nut nut-chinh-nho" disabled={!description.trim() || sending}>
                {sending ? "Đang gửi…" : "Thiết kế theo mô tả mới"}
              </button>
              <button type="button" className="nut" onClick={() => setEditingDescription(false)} disabled={sending}>
                Huỷ
              </button>
            </div>
          </form>
        ) : (
          <UserMessage description={project.mo_ta} />
        )}
        <section className="bong-agent" aria-label="Agent trả lời">
          <p>
            {project.phien_ban ? "Tôi dừng lại hỏi" : "Tôi chưa dựng mô hình"} vì mô tả có{" "}
            <strong>{total} chỗ không thể cùng đúng</strong>. Bạn chọn cách xử lý cho từng chỗ, hoặc sửa lại mô tả.
          </p>
          {understood.length > 0 && <p>Những chỗ còn lại tôi đã hiểu và sẽ làm như mô tả.</p>}
        </section>
        <section className="the khoi">
          <h2 className="nho-hon">Khi nào agent dừng lại hỏi?</h2>
          <p className="nho">
            Chỉ khi hai yêu cầu mâu thuẫn nhau, hoặc làm theo sẽ không an toàn. Chỗ nào mô tả chỉ thiếu thông tin, agent
            tự quyết, ghi lại để bạn sửa sau.
          </p>
        </section>
      </aside>

      <main className="cot-giua" aria-label="Các chỗ cần bạn chọn">
        {project.mau_thuan.map((m, i) => {
          const id = `cho-${i + 1}`;
          return (
            <section key={i} className="the khoi cho-chon">
              <span className="loai-mau-thuan">
                CHỖ {i + 1} / {total}
                {m.loai_ten ? ` · ${upperCase(m.loai_ten)}` : ""}
              </span>
              <h2 id={id}>{m.van_de}</h2>
              <div role="radiogroup" aria-labelledby={id} className="ds-lua-chon">
                {m.cach_xu_ly.map((c, j) => {
                  const { nhan: label, ta: detail } = splitOption(c);
                  return (
                    <label key={j} className="lua-chon">
                      <input
                        type="radio"
                        name={id}
                        checked={choices[i] === j}
                        onChange={() => setChoices(choices.map((x, k) => (k === i ? j : x)))}
                      />
                      <span className="noi-dung-buoc">
                        <span className="tieu-de-buoc">
                          {label}
                          {m.khuyen_dung === j && <span className="chip-khuyen">Khuyên dùng</span>}
                        </span>
                        {detail && <span className="chi-tiet-buoc">{detail}</span>}
                      </span>
                    </label>
                  );
                })}
                {m.cach_xu_ly.length === 0 && (
                  <p className="chu-phu nho">Agent không đưa cách xử lý nào cho chỗ này; hãy sửa lại mô tả.</p>
                )}
              </div>
            </section>
          );
        })}
        {error && <p className="bao-loi">{error}</p>}
        <div className="hang">
          <button
            type="button"
            className="nut nut-chinh-nho"
            disabled={!complete || sending || editingDescription}
            onClick={() => send("nhan", { noi_dung: composeAnswer(project.mau_thuan, choices) })}
          >
            {sending && !editingDescription ? "Đang gửi…" : "Tiếp tục thiết kế"}
          </button>
          <button
            type="button"
            className="nut"
            onClick={() => setEditingDescription(true)}
            disabled={editingDescription || sending}
          >
            Sửa lại mô tả
          </button>
          <span className="chu-phu nho" role="status">
            {complete ? "Đã chọn đủ. Agent sẽ bắt đầu thiết kế." : `Đã chọn ${chosenCount} / ${total} chỗ`}
          </span>
        </div>
      </main>

      {(understood.length > 0 || decisions.length > 0) && (
        <aside className="cot-phai hep" aria-label="Điều agent sẽ tự quyết">
          {understood.length > 0 && (
            <section className="the khoi">
              <h2>Đã hiểu, sẽ làm như mô tả</h2>
              <ul className="ds-hieu">
                {understood.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </section>
          )}
          {decisions.length > 0 && (
            <section className="the khoi">
              <h2>Mô tả chưa nói, agent sẽ tự quyết</h2>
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
              <span className="chu-phu nho">Bạn sửa được tất cả sau khi có mô hình.</span>
            </section>
          )}
        </aside>
      )}
    </div>
  );
}
