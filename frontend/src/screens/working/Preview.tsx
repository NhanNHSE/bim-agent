// Ảnh xem trước giữa màn đang làm, kèm tiến độ.
import { isOpenedDesign, stepProgress } from "../../lib/project/status";
import type { Project } from "../../lib/project/types";

const OUTLINE_FACES = [
  ["161.4,280 327.7,376 327.7,260.8 161.4,164.8", "#F7F8FA"],
  ["327.7,376 466.3,296 466.3,180.8 327.7,260.8", "#EDF0F4"],
  ["300,72 488.4,180.8 327.7,132.8 300,116.8", "#E3E7ED"],
  ["300,72 139.3,164.8 300,116.8", "#E3E7ED"],
  ["139.3,164.8 327.7,273.6 327.7,132.8 300,116.8", "#F2F4F7"],
  ["327.7,273.6 488.4,180.8 327.7,132.8", "#E8EBF0"],
];

/** Khối nhà nét đứt: chỗ cho ảnh xem trước khi chưa render. */
function HouseOutline() {
  return (
    <svg viewBox="60 50 520 390" role="img" aria-label="Chưa có ảnh xem trước" className="nha-khung">
      <polygon points="300,152 549.4,296 327.7,424 78.3,280" fill="#DDE5D6" stroke="#C3CDBA" strokeWidth="1" />
      {OUTLINE_FACES.map(([points, fill]) => (
        <polygon key={points} points={points} fill={fill} stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
      ))}
    </svg>
  );
}

export function Preview({ project, working }: { project: Project; working: boolean }) {
  const running = project.buoc.find((b) => b.trang_thai === "chay");
  const { done, total } = stepProgress(project.buoc);
  const percent = total ? Math.round((100 * done) / total) : 0;
  const imageVersion = project.anh_xem?.match(/v(\d{3})\/phoi_canh/)?.[1];
  const score = imageVersion ? project.cham[String(Number(imageVersion))] : undefined;
  const scoreText = score === undefined ? "" : ` · tự chấm ${String(score).replace(".", ",")}/10`;
  const withoutAI = isOpenedDesign(project);
  const caption = project.anh_xem
    ? `Ảnh xem trước nhẹ · bản v${imageVersion}${scoreText}`
    : withoutAI
      ? "Hình 3D hiện khi dựng xong"
      : "Ảnh xem trước hiện sau bước render";
  return (
    <div className="xem-truoc">
      {project.anh_xem ? <img src={project.anh_xem} alt={`Ảnh xem trước bản v${imageVersion}`} /> : <HouseOutline />}
      {working && (
        <div className="the-noi" role="status">
          <span className="tieu-de-buoc">{running?.tieu_de ?? "Đang làm"}</span>
          <span className="chi-tiet-buoc">
            {!withoutAI && `Vòng ${Math.max(project.vong, 1)} / ${project.vong_toi_da} · `}
            {`bước ${Math.min(done + 1, total)} / ${total}`}
          </span>
          <div
            className="thanh-tien-do"
            role="progressbar"
            aria-label="Tiến độ ước tính"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
          >
            <div style={{ width: `${percent}%` }} />
          </div>
        </div>
      )}
      <span className="huy-hieu">
        {caption}
      </span>
    </div>
  );
}
