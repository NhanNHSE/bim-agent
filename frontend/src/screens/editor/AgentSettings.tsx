// Cài đặt agent dùng chung cho mọi dự án.
import { useEffect, useState } from "react";
import { errorText, getJson, sendJson } from "../../api";
import { parseNumber } from "../../lib/design/fields";
import type { AgentSettingsData } from "../../lib/design/types";
import { formatNumber } from "../../lib/format";

export function AgentSettings() {
  const [settings, setSettings] = useState<AgentSettingsData | null>(null);
  const [editing, setEditing] = useState(false);
  const [rounds, setRounds] = useState("");
  const [score, setScore] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getJson<AgentSettingsData>("/api/cai-dat").then(setSettings, (e: Error) => setError(e.message));
  }, []);
  if (!settings) return error ? <p className="bao-loi">{error}</p> : null;
  const startEditing = () => {
    setRounds(String(settings.so_vong));
    setScore(formatNumber(settings.diem_anh, 1));
    setError(null);
    setEditing(true);
  };
  const save = async () => {
    const roundsValue = parseNumber(rounds);
    const scoreValue = parseNumber(score);
    const [minRounds, maxRounds] = settings.gioi_han.so_vong;
    const [minScore, maxScore] = settings.gioi_han.diem_anh;
    if (!Number.isInteger(roundsValue) || roundsValue! < minRounds || roundsValue! > maxRounds)
      return setError(`Số vòng là số nguyên từ ${minRounds} tới ${maxRounds}.`);
    if (typeof scoreValue !== "number" || scoreValue < minScore || scoreValue > maxScore)
      return setError(`Điểm hình ảnh từ ${formatNumber(minScore)} tới ${formatNumber(maxScore)}.`);
    try {
      const changes = { so_vong: roundsValue, diem_anh: scoreValue };
      setSettings(await sendJson<AgentSettingsData>("/api/cai-dat", changes, "PUT"));
      setEditing(false);
    } catch (e) {
      setError(errorText(e));
    }
  };
  return (
    <section className="the khoi" aria-labelledby="tieu-de-cai-dat">
      <h2 id="tieu-de-cai-dat">Cài đặt agent</h2>
      {editing ? (
        <form
          className="luoi-o mot-cot"
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          <div className="o-truong">
            <label htmlFor="o-so-vong">Số vòng tự sửa tối đa</label>
            <input id="o-so-vong" inputMode="numeric" value={rounds} onChange={(e) => setRounds(e.target.value)} />
            <span className="goi-y-o">
              Từ {settings.gioi_han.so_vong[0]} tới {settings.gioi_han.so_vong[1]}; mặc định {settings.mac_dinh.so_vong}
            </span>
          </div>
          <div className="o-truong">
            <label htmlFor="o-diem-anh">Điểm hình ảnh cần đạt (thang 10)</label>
            <input id="o-diem-anh" inputMode="decimal" value={score} onChange={(e) => setScore(e.target.value)} />
            <span className="goi-y-o">
              Từ {formatNumber(settings.gioi_han.diem_anh[0])} tới {formatNumber(settings.gioi_han.diem_anh[1])}; mặc định {formatNumber(settings.mac_dinh.diem_anh)}. Căn
              biệt thự mẫu đã duyệt được chấm 7.
            </span>
          </div>
          {error && <p className="loi-o">{error}</p>}
          <div className="hang-nut">
            <button type="submit" className="nut nut-chinh-nho">
              Lưu
            </button>
            <button type="button" className="nut" onClick={() => setEditing(false)}>
              Huỷ
            </button>
          </div>
          <span className="chu-phu nho-hon">Dùng chung cho mọi dự án, áp từ lần agent chạy sau.</span>
        </form>
      ) : (
        <>
          <dl className="bang-gia-dinh">
            <div>
              <dt>Số vòng tự sửa tối đa</dt>
              <dd>{settings.so_vong}</dd>
            </div>
            <div>
              <dt>Điểm hình ảnh cần đạt</dt>
              <dd>{formatNumber(settings.diem_anh, 1)} / 10</dd>
            </div>
            <div>
              <dt>Model AI</dt>
              <dd>{settings.model}</dd>
            </div>
            <div>
              <dt>Lượt gọi AI hôm nay</dt>
              <dd>{settings.luot_hom_nay}</dd>
            </div>
            <div>
              <dt>Tải máy</dt>
              <dd>
                {settings.viec_nang} việc nặng mỗi lúc, render {settings.luong_render} luồng
              </dd>
            </div>
          </dl>
          <span className="chu-phu nho-hon">
            Lượt gọi đếm các việc chạy từ giao diện này; hạn mức của gói miễn phí xem trong Google AI Studio.
          </span>
          <button type="button" className="nut nut-nho canh-trai" onClick={startEditing}>
            Sửa cài đặt
          </button>
        </>
      )}
    </section>
  );
}
