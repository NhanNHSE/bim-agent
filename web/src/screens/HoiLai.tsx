// Màn 6: agent dừng lại hỏi vì mô tả có chỗ mâu thuẫn (bản phác HoiLai). Chọn cách xử lý cho từng chỗ hoặc viết lại
// mô tả; gửi xong agent làm tiếp, trang tự chuyển sang màn đang làm.
import { useState } from "react";
import { guiJson, LoiApi } from "../api";
import { soanTraLoi, tachCach, tachGiaDinh, type DuAn } from "../lib/du-an";
import { BongMoTa } from "./DangLam";

export default function HoiLai({ d }: { d: DuAn }) {
  const n = d.mau_thuan.length;
  const [chon, setChon] = useState<(number | null)[]>(() => d.mau_thuan.map(() => null));
  const [suaMoTa, setSuaMoTa] = useState(false);
  const [moTa, setMoTa] = useState(d.mo_ta);
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const daChon = chon.filter((c) => c !== null).length;
  const du = n > 0 && daChon === n;

  const gui = async (duong: string, data: unknown) => {
    setDangGui(true);
    setLoi(null);
    try {
      await guiJson(`/api/du-an/${encodeURIComponent(d.ma)}/${duong}`, data);
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
      setDangGui(false);
    }
    // Thành công: máy chủ gửi trạng thái mới qua SSE, trang tự chuyển sang màn đang làm.
  };

  const hieu = d.yeu_cau.yeu_cau ?? [];
  const tuQuyet = d.yeu_cau.tu_quyet ?? [];

  return (
    <div className="man-du-an">
      <aside className="cot-trai hep" aria-label="Hội thoại với agent">
        {suaMoTa ? (
          <form
            className="the khoi truong"
            onSubmit={(e) => {
              e.preventDefault();
              gui("mo-ta", { mo_ta: moTa });
            }}
          >
            <label htmlFor="mo-ta-moi">Viết lại mô tả</label>
            <textarea id="mo-ta-moi" rows={10} value={moTa} onChange={(e) => setMoTa(e.target.value)} />
            <div className="hang">
              <button type="submit" className="nut nut-chinh-nho" disabled={!moTa.trim() || dangGui}>
                {dangGui ? "Đang gửi…" : "Thiết kế theo mô tả mới"}
              </button>
              <button type="button" className="nut" onClick={() => setSuaMoTa(false)} disabled={dangGui}>
                Huỷ
              </button>
            </div>
          </form>
        ) : (
          <BongMoTa moTa={d.mo_ta} />
        )}
        <section className="bong-agent" aria-label="Agent trả lời">
          <p>
            {d.phien_ban ? "Tôi dừng lại hỏi" : "Tôi chưa dựng mô hình"} vì mô tả có{" "}
            <strong>{n} chỗ không thể cùng đúng</strong>. Bạn chọn cách xử lý cho từng chỗ, hoặc sửa lại mô tả.
          </p>
          {hieu.length > 0 && <p>Những chỗ còn lại tôi đã hiểu và sẽ làm như mô tả.</p>}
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
        {d.mau_thuan.map((m, i) => {
          const id = `cho-${i + 1}`;
          return (
            <section key={i} className="the khoi cho-chon">
              <span className="loai-mau-thuan">
                CHỖ {i + 1} / {n}
                {m.loai_ten ? ` · ${m.loai_ten.toLocaleUpperCase("vi-VN")}` : ""}
              </span>
              <h2 id={id}>{m.van_de}</h2>
              <div role="radiogroup" aria-labelledby={id} className="ds-lua-chon">
                {m.cach_xu_ly.map((c, j) => {
                  const { nhan, ta } = tachCach(c);
                  return (
                    <label key={j} className="lua-chon">
                      <input
                        type="radio"
                        name={id}
                        checked={chon[i] === j}
                        onChange={() => setChon(chon.map((x, k) => (k === i ? j : x)))}
                      />
                      <span className="noi-dung-buoc">
                        <span className="tieu-de-buoc">
                          {nhan}
                          {m.khuyen_dung === j && <span className="chip-khuyen">Khuyên dùng</span>}
                        </span>
                        {ta && <span className="chi-tiet-buoc">{ta}</span>}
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
        {loi && <p className="bao-loi">{loi}</p>}
        <div className="hang">
          <button
            type="button"
            className="nut nut-chinh-nho"
            disabled={!du || dangGui || suaMoTa}
            onClick={() => gui("nhan", { noi_dung: soanTraLoi(d.mau_thuan, chon) })}
          >
            {dangGui && !suaMoTa ? "Đang gửi…" : "Tiếp tục thiết kế"}
          </button>
          <button type="button" className="nut" onClick={() => setSuaMoTa(true)} disabled={suaMoTa || dangGui}>
            Sửa lại mô tả
          </button>
          <span className="chu-phu nho" role="status">
            {du ? "Đã chọn đủ. Agent sẽ bắt đầu thiết kế." : `Đã chọn ${daChon} / ${n} chỗ`}
          </span>
        </div>
      </main>

      {(hieu.length > 0 || tuQuyet.length > 0) && (
        <aside className="cot-phai hep" aria-label="Điều agent sẽ tự quyết">
          {hieu.length > 0 && (
            <section className="the khoi">
              <h2>Đã hiểu, sẽ làm như mô tả</h2>
              <ul className="ds-hieu">
                {hieu.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </section>
          )}
          {tuQuyet.length > 0 && (
            <section className="the khoi">
              <h2>Mô tả chưa nói, agent sẽ tự quyết</h2>
              <dl className="bang-gia-dinh">
                {tuQuyet.map((s, i) => {
                  const [k, v] = tachGiaDinh(s);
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
