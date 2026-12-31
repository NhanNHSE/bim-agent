// Hình minh hoạ mặt đứng một cửa.
import { metres } from "../../lib/design/labels";
import type { Cua } from "../../lib/design/types";
import { FAINT_TEXT, LINE } from "./planDrawing";

const ARCH_RISE: Record<string, number | null> = {
  vom: null,
  vom_thap: 0.22,
  chu_nhat: 0,
  vom_go: null,
  go: 0,
  kinh: 0,
  vom_kinh: null,
};

/** Mặt đứng một cửa nhìn từ ngoài: hình lỗ cửa theo mẫu, kích thước rộng, cao và bệ cửa. */
export function DoorPreview({ door }: { door: Cua }) {
  const sill = door.be_cua_m ?? (door.loai === "cua_so" ? 0.9 : 0);
  const rise = ARCH_RISE[door.mau] ?? 0;
  const archHeight = rise === null ? door.rong_m / 2 : door.rong_m * rise;
  const k = 150 / Math.max(door.rong_m * 1.4, door.cao_m + sill + 0.3);
  const floorY = 200;
  const w = door.rong_m * k;
  const x0 = 110 - w / 2;
  const x1 = x0 + w;
  const yb = floorY - sill * k;
  const yt = yb - door.cao_m * k;
  const ys = yt + archHeight * k; // chân vòm
  const ry = Math.max(archHeight * k, 0.01);
  const outline = archHeight > 0
    ? `M ${x0} ${yb} L ${x0} ${ys} A ${w / 2} ${ry} 0 0 1 ${x1} ${ys} L ${x1} ${yb} Z`
    : `M ${x0} ${yb} L ${x0} ${yt} L ${x1} ${yt} L ${x1} ${yb} Z`;
  const sizes = [`rộng ${metres(door.rong_m)}`, `cao ${metres(door.cao_m)}`];
  if (sill) sizes.push(`bệ cách sàn ${metres(sill)}`);
  const isWood = door.loai === "cua_di" && (door.mau === "go" || door.mau === "vom_go");
  const bar = archHeight > 0 ? ys : (yt + yb) / 2; // đố ngang cửa sổ: ở chân vòm, không vòm thì ở giữa
  const glass = "#56768E";
  return (
    <figure className="minh-hoa">
      <svg viewBox="0 0 240 220" role="img"
        aria-label={`Mặt đứng ${door.id}: ${sizes.join(", ")}`}>
        <rect x="0" y={floorY} width="240" height="20" fill="#E4DED2" />
        <line x1="0" y1={floorY} x2="240" y2={floorY} stroke={LINE} strokeWidth="1.2" />
        <path d={outline} fill={isWood ? "#8A5A3B" : glass} stroke={LINE} strokeWidth="1.2" />
        {isWood && door.mau === "vom_go" && archHeight > 0 && (
          <path d={`M ${x0} ${ys} A ${w / 2} ${ry} 0 0 1 ${x1} ${ys} Z`} fill={glass} stroke={LINE} strokeWidth="0.8" />
        )}
        {isWood ? (
          <line
            x1={(x0 + x1) / 2}
            y1={archHeight > 0 && door.mau === "vom_go" ? ys : yt}
            x2={(x0 + x1) / 2}
            y2={yb}
            stroke="#5C3A24"
            strokeWidth="1.2"
          />
        ) : (
          <>
            <line x1={(x0 + x1) / 2} y1={yt + 2} x2={(x0 + x1) / 2} y2={yb} stroke="#FBFAF6" strokeWidth="2" />
            {door.loai === "cua_so" && <line x1={x0} y1={bar} x2={x1} y2={bar} stroke="#FBFAF6" strokeWidth="2" />}
          </>
        )}
        {door.loai === "cua_so" && (
          <rect x={x0 - 5} y={yb} width={w + 10} height="5" fill="#FBFAF6" stroke={LINE} strokeWidth="0.8" />
        )}
        <g stroke={FAINT_TEXT} strokeWidth="0.8">
          <line x1={x0} y1={yt - 14} x2={x1} y2={yt - 14} />
          <line x1={x0} y1={yt - 19} x2={x0} y2={yt - 9} />
          <line x1={x1} y1={yt - 19} x2={x1} y2={yt - 9} />
          <line x1={x1 + 22} y1={yt} x2={x1 + 22} y2={yb} />
          <line x1={x1 + 17} y1={yt} x2={x1 + 27} y2={yt} />
          <line x1={x1 + 17} y1={yb} x2={x1 + 27} y2={yb} />
          {sill > 0 && <line x1={x1 + 22} y1={yb} x2={x1 + 22} y2={floorY} strokeDasharray="3 2" />}
        </g>
        <g fontSize="11" fill="#3A404B">
          <text x={(x0 + x1) / 2} y={yt - 20} textAnchor="middle">{metres(door.rong_m)}</text>
          <text x={x1 + 30} y={(yt + yb) / 2 + 4}>{metres(door.cao_m)}</text>
          {sill > 0 && <text x={x1 + 30} y={(yb + floorY) / 2 + 4}>{metres(sill)}</text>}
        </g>
      </svg>
      <figcaption>Mặt đứng cửa trên tường, nhìn từ ngoài</figcaption>
    </figure>
  );
}
