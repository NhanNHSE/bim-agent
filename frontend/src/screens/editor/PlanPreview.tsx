// Hình minh hoạ mặt bằng cho khu đất, khối, mái, bậc, dốc xe (phòng và cửa đã có mặt bằng kéo thả). Vẽ thẳng từ bản nháp
// nên đổi số là hình đổi ngay, trước cả khi dựng lại mô hình. Khối nhà thì kéo được ngay trên hình (BlockEditor.tsx).
import type { RefObject, SVGProps } from "react";
import { lowerCase } from "../../lib/format";
import { blockOnStorey, doorSegment, grow, storeyIndex } from "../../lib/design/geometry";
import { storeyOf } from "../../lib/design/items";
import { sizeText } from "../../lib/design/labels";
import type { BanThietKe, Khoi } from "../../lib/design/types";
import { ACCENT, BALCONY_FILL, FAINT_LINE, FAINT_TEXT, LINE, planAxes, STEP_FILL } from "./planDrawing";

/** Tầng để vẽ mục đang chọn: tầng chứa nó, không thì tầng trệt; khối chỉ nằm dưới hầm thì vẽ hầm. */
function shownStorey(design: BanThietKe, selected: string): string {
  const ground = Math.max(0, design.tang.findIndex((t) => !t.ham));
  const block = design.khoi.find((k) => k.id === selected);
  if (block && !blockOnStorey(block, ground, design)) return block.tu_tang;
  return storeyOf(design, selected) ?? design.tang[ground].id;
}

/** Nhóm khối kéo được trên hình. `from`: chỗ cũ của nhóm, vẽ nét đứt trong lúc kéo. `failed`: chỗ đang kéo tới không
 * lưu được. */
type MovingBlocks = {
  svgRef: RefObject<SVGSVGElement | null>;
  blocks: string[];
  from: Khoi[];
  locked: boolean;
  failed: boolean;
  label: string;
  events: SVGProps<SVGGElement>;
};

/** Mặt bằng một tầng nhìn từ trên, đường ở phía dưới hình. Tô xanh mục đang chọn và ghi kích thước của nó. */
export function PlanPreview({ design, selected, moving }: {
  design: BanThietKe; selected: string; moving?: MovingBlocks;
}) {
  const storeyId = shownStorey(design, selected);
  const i = storeyIndex(design, storeyId);
  const storeyName = lowerCase(design.tang[i]?.ten ?? "");
  const { rong_m: width, dai_m: depth } = design.khu_dat;
  const { flipY, rect } = planAxes(depth);
  const textSize = Math.max(width, depth) / 34;
  const margin = textSize * 2.2;

  const blocks = design.khoi.filter((k) => blockOnStorey(k, i, design));
  const rooms = design.phong.filter((p) => p.tang === storeyId);
  const balconies = (design.ban_cong ?? []).filter((b) => b.tang === storeyId);
  const columns = (design.cot ?? []).filter((c) => c.tang === storeyId);
  const doors = (design.cua ?? []).filter((c) => rooms.some((p) => p.id === c.phong));
  const onGround = design.tang.findIndex((t) => !t.ham) === i;
  const steps = onGround ? (design.bac ?? []) : [];
  const ramps = onGround ? (design.doc_xe ?? []) : [];
  const roof = (design.mai ?? []).find((m) => m.id === selected);

  const isSite = selected === "_khu_dat";
  const selectedRect = [...steps, ...ramps, ...design.khoi, ...(roof ? [roof] : [])].find((x) => x.id === selected)?.hcn;
  const siteSize = sizeText({ x: 0, y: 0, rong: width, sau: depth });
  const caption = isSite ? `, khu đất ${siteSize}` : selectedRect ? `, mục đang chọn ${sizeText(selectedRect)}` : "";

  return (
    <figure className="minh-hoa">
      <svg
        ref={moving?.svgRef}
        viewBox={`${-margin} ${-margin} ${width + 2 * margin} ${depth + 3.2 * margin}`}
        role={moving ? "group" : "img"}
        aria-label={`Mặt bằng ${storeyName}${caption}`}
      >
        <rect x={0} y={0} width={width} height={depth} fill="#FAFAF7" stroke={isSite ? ACCENT : FAINT_LINE}
          strokeWidth={isSite ? 2 : 1} strokeDasharray={isSite ? undefined : "4 3"} vectorEffect="non-scaling-stroke" />
        {[...steps, ...ramps].map((b) => (
          <rect key={b.id} {...rect(b.hcn)} fill={STEP_FILL} stroke={FAINT_LINE} vectorEffect="non-scaling-stroke" />
        ))}
        {balconies.map((b) => (
          <rect
            key={b.id}
            {...rect(b.hcn)}
            fill={BALCONY_FILL}
            stroke={FAINT_LINE}
            strokeDasharray="3 2"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {blocks.map((x) => (
          <rect
            key={x.id}
            {...rect(x.hcn)}
            fill="#FFFFFF"
            stroke={LINE}
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {rooms.map(({ id, ten, hcn }) => {
          const maxChars = hcn.rong / (textSize * 0.55);
          return (
            <g key={id}>
              <rect {...rect(hcn)} fill="none" stroke={FAINT_LINE} vectorEffect="non-scaling-stroke" />
              {hcn.rong > textSize * 4 && hcn.sau > textSize * 1.6 && (
                <text x={hcn.x + hcn.rong / 2} y={flipY(hcn.y + hcn.sau / 2)} fontSize={textSize} textAnchor="middle"
                  dominantBaseline="middle" fill={FAINT_TEXT}>
                  {ten.length > maxChars ? `${ten.slice(0, Math.max(3, Math.floor(maxChars) - 1))}…` : ten}
                </text>
              )}
            </g>
          );
        })}
        {columns.map((c) => (
          <circle key={c.id} cx={c.x} cy={flipY(c.y)} r={(c.duong_kinh_m ?? 0.32) / 2} fill={LINE} />
        ))}
        {doors.map((c) => {
          const [x1, y1, x2, y2] = doorSegment(rooms.find((p) => p.id === c.phong)!.hcn, c);
          return (
            <line key={c.id} x1={x1} y1={flipY(y1)} x2={x2} y2={flipY(y2)} stroke="#7D8593" strokeWidth={3.5}
              strokeLinecap="butt" vectorEffect="non-scaling-stroke" />
          );
        })}
        {selectedRect && (
          <rect
            {...rect(selectedRect)}
            fill="rgba(31,95,191,0.14)"
            stroke={ACCENT}
            strokeWidth={2.5}
            vectorEffect="non-scaling-stroke"
          />
        )}
        {roof && (
          // mép mái vươn ra ngoài tường
          <rect
            {...rect(grow(roof.hcn, roof.vuon_m ?? 0.8))}
            fill="none"
            stroke={ACCENT}
            strokeDasharray="6 4"
            vectorEffect="non-scaling-stroke"
          />
        )}
        {selectedRect && (
          <text x={selectedRect.x + selectedRect.rong / 2} y={flipY(selectedRect.y + selectedRect.sau) - textSize * 0.6}
            fontSize={textSize} textAnchor="middle" fill={ACCENT} fontWeight={600}>
            {sizeText(selectedRect)}
          </text>
        )}
        {moving?.from.map((k) => (
          <rect key={k.id} {...rect(k.hcn)} fill="none" stroke={FAINT_LINE} strokeDasharray="4 3"
            vectorEffect="non-scaling-stroke" pointerEvents="none" />
        ))}
        {moving && (
          <g role="button" tabIndex={moving.locked ? -1 : 0} aria-label={moving.label} aria-disabled={moving.locked}
            className={`tay-khoi${moving.locked ? " bi-khoa" : ""}${moving.failed ? " hong" : ""}`} {...moving.events}>
            <title>{`${moving.label}: kéo trên hình, hoặc dùng phím mũi tên`}</title>
            {design.khoi.filter((k) => moving.blocks.includes(k.id)).map((k) => (
              <rect key={k.id} {...rect(k.hcn)} vectorEffect="non-scaling-stroke" />
            ))}
          </g>
        )}
        <text x={width / 2} y={depth + textSize * 1.9} fontSize={textSize} textAnchor="middle" fill={FAINT_TEXT}>
          Đường · mặt tiền
        </text>
      </svg>
      <figcaption>
        {isSite ? "Khu đất và mặt bằng tầng 1" : `Mặt bằng ${storeyName}`}, nhìn từ trên; đường ở phía dưới
      </figcaption>
    </figure>
  );
}
