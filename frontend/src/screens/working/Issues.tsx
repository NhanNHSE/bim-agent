// Vấn đề tìm thấy qua từng vòng kiểm tra.
import { capitalize, upperCase, versionCode } from "../../lib/format";
import type { CheckRound, Finding } from "../../lib/project/types";

function IssueCard({ f, working, isLast }: { f: Finding; working: boolean; isLast: boolean }) {
  return (
    <article className={`van-de van-de-${f.muc.replace("_", "-")}`}>
      <span className="loai-van-de">
        {f.muc === "loi" ? "LỖI" : "CẢNH BÁO"} · {upperCase(f.nhom_ten)}
      </span>
      <span className="tieu-de-buoc">{capitalize(f.noi_dung)}</span>
      {(f.nguon || f.doi_tuong.length > 0) && (
        <span className="chi-tiet-van-de">
          {f.doi_tuong.length > 0 && `Ở: ${f.doi_tuong.join(", ")}. `}
          {f.nguon && `Điều khoản: ${f.nguon}.`}
        </span>
      )}
      {f.da_sua ? (
        <span className="da-sua">
          Đã sửa ở vòng {f.da_sua.vong} (bản {versionCode(f.da_sua.phien_ban)})
        </span>
      ) : isLast && working && f.muc === "loi" ? (
        <span className="dang-sua">Agent đang sửa</span>
      ) : null}
    </article>
  );
}

export function Issues({ rounds, working }: { rounds: CheckRound[]; working: boolean }) {
  return (
    <section className="the khoi">
      <h2>Vấn đề tìm thấy</h2>
      {rounds.length === 0 && (
        <p className="chu-phu nho">Chưa dựng mô hình vòng nào. Mỗi vòng dựng, agent kiểm đủ bộ luật.</p>
      )}
      {rounds.map((v, i) => {
        const isLast = i === rounds.length - 1;
        const shown = v.phat_hien.slice(0, 6);
        return (
          <div key={v.vong} className="vong-kiem">
            <h3>
              Vòng {v.vong} · bản {versionCode(v.phien_ban)}
              <span className="chu-phu">
                {v.dem.loi ? ` · ${v.dem.loi} lỗi` : " · không còn lỗi"}
                {v.dem.canh_bao ? `, ${v.dem.canh_bao} cảnh báo` : ""}
              </span>
            </h3>
            {shown.map((f, j) => (
              <IssueCard key={j} f={f} working={working} isLast={isLast} />
            ))}
            {v.phat_hien.length > shown.length && (
              <p className="chu-phu nho">và {v.phat_hien.length - shown.length} vấn đề khác</p>
            )}
          </div>
        );
      })}
    </section>
  );
}
