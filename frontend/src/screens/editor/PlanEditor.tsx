// Mặt bằng tầng kéo thả được: kéo tường ngăn để đổi cỡ phòng, kéo cửa để dời chỗ. Phần kéo ở usePlanDrag.ts, các lớp vẽ
// ở PlanLayers.tsx.
import { lowerCase } from "../../lib/format";
import { useMemo, useRef } from "react";
import { movableWalls, wallLines } from "../../lib/design/drag";
import { groundStoreyId } from "../../lib/design/items";
import type { BanThietKe, HCN } from "../../lib/design/types";
import { DoorHandle, RoomLabels, WallHandle, WallLines } from "./PlanLayers";
import { ACCENT, BALCONY_FILL, FAINT_LINE, FAINT_TEXT, LINE, planAxes, STEP_FILL } from "./planDrawing";
import type { SaveEdits } from "./save";
import { usePlanDrag } from "./usePlanDrag";

const SELECTED_FILL = "#DCE7F7";
const RESIZING_FILL = "#EEF4FC";

/** Khung nhìn vừa đủ nhà, ban công và bậc của tầng; không cần cả khu đất. */
function frameOf(rects: HCN[]) {
  const x0 = Math.min(...rects.map((h) => h.x));
  const x1 = Math.max(...rects.map((h) => h.x + h.rong));
  const y0 = Math.min(...rects.map((h) => h.y));
  const y1 = Math.max(...rects.map((h) => h.y + h.sau));
  const height = Math.max(y1 - y0, (x1 - x0) * 0.62);
  const textSize = Math.max(x1 - x0, height * 1.3) / 52; // cỡ chữ đọc được dù nhà 10 m hay 90 m
  return { x0, x1, y0, y1, textSize, margin: textSize * 2.4 };
}

export function PlanEditor({ design, tang, selected, locked, save, onSelect, undo, newIssueCount }: {
  design: BanThietKe;
  tang: string;
  selected: string;
  locked: boolean;
  save: SaveEdits;
  onSelect: (key: string) => void;
  undo: (() => Promise<void>) | null;
  newIssueCount: number; // số vấn đề mới của bản nháp so với bản gốc
}) {
  const svgRef = useRef<SVGSVGElement>(null);
  const storey = design.tang.find((t) => t.id === tang)!;
  const storeyId = storey.giong_tang ?? tang; // tầng điển hình: phòng khai ở tầng mẫu
  const sample = storey.giong_tang ? design.tang.find((t) => t.id === storey.giong_tang) : null;
  const walls = useMemo(() => movableWalls(design, storeyId), [design, storeyId]);
  const { drag, shown, saving, notice, clearNotice, status, isMoving, wallEvents, doorEvents } = usePlanDrag({
    design, svgRef, locked, save, onSelect,
  });

  const onStorey = <T extends { tang: string }>(items: T[] | undefined) =>
    (items ?? []).filter((x) => x.tang === storeyId);
  const rooms = onStorey(shown.phong);
  const balconies = onStorey(shown.ban_cong);
  const doors = (shown.cua ?? []).filter((c) => rooms.some((p) => p.id === c.phong));
  const steps = groundStoreyId(design) === storeyId ? (shown.bac ?? []) : [];
  // khung nhìn theo bản đã lưu, không theo bản xem trước: hình không giật trong lúc kéo
  const framed = [...onStorey(design.phong), ...onStorey(design.ban_cong), ...steps].map((x) => x.hcn);
  if (!framed.length) return null;
  const { x0, x1, y0, y1, textSize, margin } = frameOf(framed);
  const axes = planAxes(design.khu_dat.dai_m);
  const { flipY, rect } = axes;
  const size = { width: x1 - x0 + 2 * margin, height: y1 - y0 + 2 * margin + textSize * 1.4 };
  const viewBox = [x0 - margin, flipY(y1) - margin, size.width, size.height].join(" ");
  const layer = { axes, textSize };
  const storeyName = lowerCase(storey.ten);
  const resizingRooms = drag?.kind === "wall" ? [...drag.wall.low, ...drag.wall.high].map((p) => p.id) : [];

  const hint = locked
    ? "Đang có việc chạy nên chưa sửa được."
    : "Kéo tường ngăn để đổi cỡ phòng, kéo cửa để dời chỗ. Bấm vào phòng hay cửa để sửa bằng số.";
  const newIssues =
    newIssueCount > 0 &&
    `Kiểm tra nhanh thấy ${newIssueCount} vấn đề mới, xem ở khung bên dưới. Bấm Hoàn tác để bỏ bước vừa rồi.`;
  const legend = "Ô nâu là cửa đi, ô xanh là cửa sổ. Kích thước phòng theo mét, tính cả bề dày tường.";

  return (
    <section className="the khoi mat-bang-keo" aria-labelledby="ten-mat-bang">
      <div className="hang-giua dau-mat-bang">
        <div className="cot-ten">
          <h2 id="ten-mat-bang">Mặt bằng {storeyName}</h2>
          <span className="chu-phu nho">
            {hint}
            {sample && ` Tầng này giống ${lowerCase(sample.ten)}: sửa ở đây là sửa mọi tầng giống nhau.`}
          </span>
        </div>
        <button
          type="button"
          className="nut nut-nho"
          title="Ctrl+Z"
          disabled={!undo || locked || saving}
          onClick={() => {
            clearNotice();
            void undo?.();
          }}
        >
          Hoàn tác
        </button>
      </div>
      <svg
        ref={svgRef}
        viewBox={viewBox}
        className={isMoving ? "dang-keo" : undefined}
        role="group"
        aria-label={`Mặt bằng ${storeyName}, kéo thả được`}
      >
        {steps.map((b) => (
          <rect key={b.id} {...rect(b.hcn)} fill={STEP_FILL} stroke={FAINT_LINE} vectorEffect="non-scaling-stroke" />
        ))}
        {balconies.map((b) => (
          <rect key={b.id} {...rect(b.hcn)} fill={b.id === selected ? SELECTED_FILL : BALCONY_FILL}
            stroke={b.id === selected ? ACCENT : FAINT_LINE} vectorEffect="non-scaling-stroke" className="bam-duoc"
            onClick={() => onSelect(b.id)}>
            <title>{b.ten}</title>
          </rect>
        ))}
        {rooms.map((p) => (
          <rect key={p.id} {...rect(p.hcn)} data-phong={p.id} className="bam-duoc" onClick={() => onSelect(p.id)}
            fill={p.id === selected ? SELECTED_FILL : resizingRooms.includes(p.id) ? RESIZING_FILL : "#FFFFFF"}>
            <title>{p.ten}</title>
          </rect>
        ))}
        <WallLines lines={wallLines(shown, storeyId)} {...layer} />
        {onStorey(shown.cot).map((c) => (
          <circle key={c.id} cx={c.x} cy={flipY(c.y)} r={Math.max(c.duong_kinh_m ?? 0.32, textSize * 0.35) / 2}
            fill={c.id === selected ? ACCENT : LINE} className="bam-duoc" onClick={() => onSelect(c.id)}>
            <title>{`Cột ${c.id}`}</title>
          </circle>
        ))}
        <RoomLabels rooms={rooms} {...layer} />
        {walls.map((w) => {
          const active = drag?.kind === "wall" && drag.wall.id === w.id;
          return (
            <WallHandle
              key={w.id}
              wall={w}
              v={active ? drag.v : w.v}
              active={active}
              locked={locked}
              events={wallEvents(w)}
              {...layer}
            />
          );
        })}
        {doors.map((c) => (
          <DoorHandle
            key={c.id}
            door={c}
            room={rooms.find((p) => p.id === c.phong)!}
            selected={c.id === selected}
            locked={locked}
            events={doorEvents(c)}
            {...layer}
          />
        ))}
        <text
          x={(x0 + x1) / 2}
          y={flipY(y0) + margin + textSize * 0.6}
          fontSize={textSize * 0.9}
          textAnchor="middle"
          fill={FAINT_TEXT}
        >
          Phía đường
        </text>
      </svg>
      <p className={`trang-thai-keo${notice?.isError ? " bao-loi" : ""}`} role="status">
        {saving ? "Đang lưu và kiểm tra nhanh…" : status || notice?.text || newIssues || legend}
      </p>
    </section>
  );
}
