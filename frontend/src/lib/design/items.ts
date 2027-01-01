// Tra mục trong bản thiết kế: theo khoá đang chọn, theo cấu kiện bấm ở hình 3D; mục thuộc tầng nào.
import { LIST_SECTIONS, SHARED_ITEMS, type BanThietKe, type Cua, type SelectedItem } from "./types";

/** Id của tầng 1 (tầng đầu tiên không phải hầm, sàn ở ±0.00). */
export function groundStoreyId(design: BanThietKe): string | undefined {
  return (design.tang.find((t) => !t.ham) ?? design.tang[0])?.id;
}

/** Mục ứng với một khoá chọn: mục của danh sách (theo id) hoặc mục chung. */
export function findItem(itemKey: string, design: BanThietKe): SelectedItem | null {
  switch (SHARED_ITEMS[itemKey as keyof typeof SHARED_ITEMS]) {
    case "khu_dat":
      return { muc: "khu_dat", it: design.khu_dat };
    case "phong_cach":
      return { muc: "phong_cach", it: design.phong_cach ?? {} };
    case "gia_dinh":
      return { muc: "gia_dinh", it: design.gia_dinh ?? [] };
    case "ket_cau":
      return { muc: "ket_cau", it: null };
  }
  for (const muc of LIST_SECTIONS) {
    const it = ((design[muc] ?? []) as { id: string }[]).find((x) => x.id === itemKey);
    if (it) return { muc, it } as SelectedItem;
  }
  return null;
}

/** Các nút phải mở để thấy mục đang chọn. */
export function ancestors(itemKey: string, design: BanThietKe): string[] {
  const c = (design.cua ?? []).find((x) => x.id === itemKey);
  if (c) {
    const p = design.phong.find((x) => x.id === c.phong);
    return p ? [p.tang, p.id] : [];
  }
  const onStorey = [...design.phong, ...(design.ban_cong ?? []), ...(design.cot ?? [])].find((x) => x.id === itemKey);
  if (onStorey) return [onStorey.tang];
  if (design.khoi.length > 1 && design.khoi.some((k) => k.id === itemKey)) return ["_khoi"];
  return [];
}

/** Cấu kiện ở tầng điển hình mang id "<id gốc>~<id tầng>" (vd "P2-ngu~T5", "BC~T5-SAN"): bỏ phần "~<id tầng>". */
export function stripCopySuffix(id: string, design: BanThietKe): string {
  for (const t of design.tang) {
    const k = `~${t.id}`;
    const i = id.indexOf(k);
    if (i > 0 && (i + k.length === id.length || id[i + k.length] === "-"))
      return id.slice(0, i) + id.slice(i + k.length);
  }
  return id;
}

// Mã cấu kiện → id mục sinh ra nó: phào cửa, lan can và sàn ban công; tôn đầu hồi, kèo, xà gồ, cột cửa trời của mái tôn
// ("<mái>-HOI1", "<mái>-KEO03"…); dầm ray và vai cột của cầu trục.
const PART_OF_ITEM = [
  /^CHI-(.+)$/,
  /^CT-(.+?)(?:-LCT?)?$/,
  /^TM-(.+)$/,
  /^(.+)-(?:SAN|LAT|LC|PHAO|TC|CO|BON)$/,
  /^(.+)-(?:HOI|KEO|XG|CT)\d+$/,
  /^(.+)-(?:DR|VC)\d+$/,
];
// Tường, ô trống, sàn, nền, phào → id tầng.
const PART_OF_STOREY = [/^(.+)-(?:T[NT]|OT)\d+$/, /^SAN-(.+)-\d+$/, /^NEN-(.+)-\d+$/, /^PHAO-(.+?)(?:-\d+)?$/];

/** Cấu kiện bấm trong hình 3D (mã IFC) → mục sửa được: cửa, phòng… là chính nó; phào, lan can, sàn ban công về mục
 * sinh ra nó; tường và sàn về tầng; cột, dầm, móng của khung về "Kết cấu sơ bộ". Không đoán được thì null. */
export function itemFromElement(id: string, design: BanThietKe): string | null {
  id = stripCopySuffix(id, design);
  const exists = (k: string) => findItem(k, design) !== null && !(k in SHARED_ITEMS);
  if (exists(id)) return id;
  for (const re of PART_OF_ITEM) {
    const g = id.match(re)?.[1];
    if (g && exists(g)) return g;
  }
  // vách kính treo: "<vách>-<tầng>", đố và tấm kính "<vách>-<tầng>-K001"
  const wallId = id.replace(/-[DNKB]\d{3}$/, "");
  for (const t of design.tang) {
    const g = wallId.endsWith(`-${t.id}`) ? wallId.slice(0, -t.id.length - 1) : "";
    if (g && (design.vach_kinh ?? []).some((v) => v.id === g)) return g;
  }
  for (const re of PART_OF_STOREY) {
    const g = id.match(re)?.[1];
    if (g && design.tang.some((t) => t.id === g)) return g;
  }
  if (/^NEN-\d+$/.test(id)) return groundStoreyId(design) ?? null;
  if (/^(C-\d+(-.+)?|D-.+-\d+|GM-\d+|M-C-\d+|XGT\d+)$/.test(id)) return "_ket_cau";
  return null;
}

/** Các cửa khác cùng kiểu với cửa này (cùng loại, mẫu, kích thước) trên cùng tầng: để sửa một lần cho cả dãy. */
export function sameKindDoors(design: BanThietKe, c: Cua): Cua[] {
  const storeyOfDoor = (x: Cua) => design.phong.find((p) => p.id === x.phong)?.tang;
  const sameKind = (x: Cua) => x.loai === c.loai && x.mau === c.mau && x.rong_m === c.rong_m && x.cao_m === c.cao_m;
  return (design.cua ?? []).filter((x) => x.id !== c.id && sameKind(x) && storeyOfDoor(x) === storeyOfDoor(c));
}

/** Tầng chứa một phòng, cửa, ban công, cột hay mái; mục khác thì undefined. */
export function storeyOf(design: BanThietKe, id: string): string | undefined {
  const c = (design.cua ?? []).find((x) => x.id === id);
  if (c) return design.phong.find((p) => p.id === c.phong)?.tang;
  return (
    design.phong.find((p) => p.id === id)?.tang ??
    (design.ban_cong ?? []).find((b) => b.id === id)?.tang ??
    (design.cot ?? []).find((b) => b.id === id)?.tang ??
    (design.mai ?? []).find((r) => r.id === id)?.tren_tang
  );
}
