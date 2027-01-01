// Khu đất đang có gì: các mục ngoài trời theo từng tầng, và phần nhô ra ngoài mặt tường phải chừa tới ranh đất.
import { standsAlone } from "./blockGroups";
import { blockOnStorey, grow, storeyIndex, type Side } from "./geometry";
import { groundStoreyId } from "./items";
import type { BanThietKe, Cot, HCN, Khoi, Mai } from "./types";
import { lowerCase } from "../format";

export const TRIM = 0.15; // m: phào tầng, phào quanh cửa, nền và mép ban công nhô ra ngoài mặt tường
const PUBLIC_TRIM = 0.2; // m: nhà công cộng còn có cột to hơn bề dày tường, nhô ra ngoài mặt tường
const FINS = 0.35; // m: bề sâu lam mặc định của máy chủ
const CURVED_CORNER = 1.1; // m: đầu đao mái cong vươn thêm ngoài độ vươn khai báo
const ALONE_GAP = 0.6; // m: không đặt gì áp vào nhà phụ đứng rời
const GUTTER = 0.3; // m: máng nước ở mép mái tôn

/** Mái dốc vươn ra khỏi mặt tường bao xa; độ vươn mặc định như máy chủ. */
export function roofReach({ kieu, vuon_m = 0.8 }: Pick<Mai, "kieu" | "vuon_m">): number {
  if (kieu === "bang") return 0;
  return vuon_m + (kieu === "cong" ? CURVED_CORNER : kieu === "ton" ? GUTTER : 0);
}

export const isHome = (design: BanThietKe) => (design.loai_cong_trinh ?? "nha_o") === "nha_o";

/** Mặt tường ngoài phải cách ranh đất ít nhất chừng này. */
export const wallTrim = (design: BanThietKe) => (isHome(design) ? TRIM : PUBLIC_TRIM);

/** Hình khối nhà kể cả phần nhô ra ngoài mặt tường: phào, cột, lam che nắng. */
export function blockEnvelope(design: BanThietKe, k: Khoi): HCN {
  const trim = wallTrim(design);
  const out = (side: Side) =>
    Math.max(trim, ...(design.lam ?? []).filter((l) => l.khoi === k.id && l.canh === side).map((l) => l.sau_m ?? FINS));
  const { x, y, rong, sau } = k.hcn;
  const [left, front] = [out("trai"), out("truoc")];
  return { x: x - left, y: y - front, rong: rong + left + out("phai"), sau: sau + front + out("sau") };
}

/** Ô vuông ôm thân cột. */
export const columnRect = (c: Cot): HCN => {
  const d = c.duong_kinh_m ?? 0.32;
  return { x: c.x - d / 2, y: c.y - d / 2, rong: d, sau: d };
};

export type OutdoorItem = { id: string; name: string; hcn: HCN; storey: number };

/** Mọi mục ngoài trời: ban công, bậc, dốc xe, cột. */
export function outdoorItems(design: BanThietKe): OutdoorItem[] {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  return [
    ...(design.ban_cong ?? []).map((b) => ({
      id: b.id, name: lowerCase(b.ten), hcn: b.hcn, storey: storeyIndex(design, b.tang),
    })),
    ...(design.bac ?? []).map((b) => ({ id: b.id, name: `bậc ${b.id}`, hcn: b.hcn, storey: ground })),
    ...(design.doc_xe ?? []).map((d) => ({ id: d.id, name: `dốc xe ${d.id}`, hcn: d.hcn, storey: ground })),
    ...(design.cot ?? []).map((c) => ({
      id: c.id, name: `cột ${c.id}`, hcn: columnRect(c), storey: storeyIndex(design, c.tang),
    })),
  ];
}

/** Chỗ đã có vật đứng ở các tầng thứ `from` tới `to`: khối nhà, mục ngoài trời. */
export function occupied(design: BanThietKe, from: number, to: number): HCN[] {
  const storeys = Array.from({ length: to - from + 1 }, (_, n) => from + n);
  return [
    ...design.khoi.filter((k) => storeys.some((i) => blockOnStorey(k, i, design)))
      .map((k) => (standsAlone(k) ? { hcn: grow(k.hcn, ALONE_GAP) } : k)),
    ...outdoorItems(design).filter((x) => from <= x.storey && x.storey <= to),
  ].map((x) => x.hcn);
}
