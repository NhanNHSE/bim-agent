// Nhật ký công cụ agent đã gọi.
import { useState } from "react";
import type { LogTurn } from "../../lib/design/types";

export function AgentLog({ turns }: { turns: LogTurn[] }) {
  const [turnIndex, setTurnIndex] = useState(0);
  if (!turns.length) return null;
  const turn = turns[Math.min(turnIndex, turns.length - 1)];
  return (
    <section className="the khoi" aria-labelledby="tieu-de-nhat-ky">
      <div className="hang-giua dau-nhat-ky">
        <h2 id="tieu-de-nhat-ky">Nhật ký agent</h2>
        {turns.length > 1 ? (
          <select
            aria-label="Chọn lượt"
            value={turnIndex}
            onChange={(e) => setTurnIndex(Number(e.target.value))}
            className="chon-luot"
          >
            {turns.map((x, k) => (
              <option key={k} value={k}>
                {k === 0 ? `Lần gần nhất · ${x.tieu_de}` : x.tieu_de}
              </option>
            ))}
          </select>
        ) : (
          <span className="chu-phu nho">{turn.tieu_de}</span>
        )}
      </div>
      <span className="chu-phu nho-hon">Từng công cụ agent đã gọi, theo thứ tự</span>
      {turn.dong.length === 0 ? (
        <p className="chu-phu nho">Lượt này không gọi công cụ nào.</p>
      ) : (
        <div className="bang-nhat-ky" role="table" aria-label={`Nhật ký: ${turn.tieu_de}`}>
          {turn.dong.map((r, k) => (
            <div key={k} role="row" className={`dong-nhat-ky${r.loi ? " loi" : ""}`}>
              <span role="cell" className="gio">
                {r.gio}
              </span>
              <span role="cell" className="cong-cu">
                {r.cong_cu}
              </span>
              <span role="cell">{r.tom_tat}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
