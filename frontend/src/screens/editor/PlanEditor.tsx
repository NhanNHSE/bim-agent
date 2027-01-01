// Mặt bằng tầng kéo thả được: kéo tường ngăn để đổi cỡ phòng, tường ngoài để nới nhà, kéo cửa và cột để dời chỗ. Phần kéo
// ở usePlanDrag.ts, các lớp vẽ ở PlanLayers.tsx.
import { lowerCase } from "../../lib/format";
import { useMemo, useRef } from "react";
import { overlapLength, TOLERANCE } from "../../lib/design/geometry";
import { innerWalls } from "../../lib/design/innerWalls";
import { groundStoreyId } from "../../lib/design/items";
import { outerWalls } from "../../lib/design/outerWalls";
import type { BanThietKe, HCN } from "../../lib/design/types";
import { wallLines, type Wall } from "../../lib/design/walls";
import { ColumnHandle, DoorHandle, RoomLabels, WallHandle, WallLines } from "./PlanLayers";
import { ACCENT, BALCONY_FILL, FAINT_LINE, FAINT_TEXT, planAxes, STEP_FILL } from "./planDrawing";
import type { SaveEdits } from "./save";
import { usePlanDrag } from "./usePlanDrag";

const SELECTED_FILL = "#DCE7F7";
const RESIZING_FILL = "#EEF4FC";

/** Tường kéo được của một tầng. Tường ngăn nối liền tường ngoài thì đi theo tường ngoài, không có tay kéo riêng. */
function wallsOf(design: BanThietKe, tang: string): Wall[] {
  const outer = outerWalls(design, tang);
  const partOf = (w: Wall, o: Wall) =>
    o.axis === w.axis && Math.abs(o.v - w.v) < TOLERANCE && o.spans.some((d) => overlapLength(d, w.spans[0]) > TOLERANCE);
  return [...outer, ...innerWalls(design, tang).filter((w) => !outer.some((o) => partOf(w, o)))];
}

/** Khung nhìn vừa nhà, ban công và bậc của tầng, chừa chỗ quanh nhà để nới tường ngoài ra; không cần cả khu đất. */
function frameOf(rects: HCN[]) {
  const x0 = Math.min(...rects.map((h) => h.x));
  const x1 = Math.max(...rects.map((h) => h.x + h.rong));
  const y0 = Math.min(...rects.map((h) => h.y));
  const y1 = Math.max(...rects.map((h) => h.y + h.sau));
  const height = Math.max(y1 - y0, (x1 - x0) * 0.62);
  const textSize = Math.max(x1 - x0, height * 1.3) / 52; // cỡ chữ đọc được dù nhà 10 m hay 90 m
  return { x0, x1, y0, y1, textSize, margin: textSize * 5 };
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
  const walls = useMemo(() => wallsOf(design, storeyId), [design, storeyId]);
  const {
    drag, shown, saving, notice, clearNotice, status, isMoving, wallEvents, doorEvents, columnEvents,
  } = usePlanDrag({ design, svgRef, locked, save, onSelect });

  const onStorey = <T extends { tang: string }>(items: T[] | undefined) =>
    (items ?? []).filter((x) => x.tang === storeyId);
  const rooms = onStorey(shown.phong);
  const balconies = onStorey(shown.ban_cong);
  const doors = (shown.cua ?? []).filter((c) => rooms.some((p) => p.id === c.phong));
  const stepsOf = (d: BanThietKe) => (groundStoreyId(design) === storeyId ? (d.bac ?? []) : []);
  // khung nhìn theo bản đã lưu, không theo bản xem trước: hình không giật trong lúc kéo
  const framed = [...onStorey(design.phong), ...onStorey(design.ban_cong), ...stepsOf(design)].map((x) => x.hcn);
  if (!framed.length) return null;
  const { x0, x1, y0, y1, textSize, margin } = frameOf(framed);
  const axes = planAxes(design.khu_dat.dai_m);
  const { flipY, rect } = axes;
  const size = { width: x1 - x0 + 2 * margin, height: y1 - y0 + 2 * margin + textSize * 1.4 };
  const viewBox = [x0 - margin, flipY(y1) - margin, size.width, size.height].join(" ");
  const layer = { axes, textSize };
  const storeyName = lowerCase(storey.ten);
  const dragged = drag?.wall;
  const resizingRooms = dragged ? [...dragged.wall.low, ...dragged.wall.high].map((p) => p.id) : [];
  const lot = { x: 0, y: 0, rong: design.khu_dat.rong_m, sau: design.khu_dat.dai_m };

  const hint = locked
    ? "Đang có việc chạy nên chưa sửa được."
    : "Kéo tường ngăn để đổi cỡ phòng, tường ngoài để nới nhà, kéo cửa và cột để dời chỗ. Bấm vào mục nào để sửa mục đó bằng số.";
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
        <rect {...rect(lot)} fill="none" stroke={FAINT_LINE} strokeDasharray="8 5" vectorEffect="non-scaling-stroke">
          <title>Ranh đất</title>
        </rect>
        {stepsOf(shown).map((b) => (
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
        <RoomLabels rooms={rooms} {...layer} />
        {walls.map((w) => {
          const active = dragged?.wall.id === w.id;
          return (
            <WallHandle
              key={w.id}
              wall={w}
              v={active ? dragged.v : w.v}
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
        {onStorey(shown.cot).map((c) => {
          const saved = design.cot!.find((x) => x.id === c.id)!;
          return (
            <ColumnHandle key={c.id} column={c} selected={c.id === selected} locked={locked}
              events={columnEvents(saved)} {...layer} />
          );
        })}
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
        {saving ? "Đang lưu và kiểm tra nhanh…" : status || [notice?.text, newIssues].filter(Boolean).join(" ") || legend}
      </p>
    </section>
  );
}
