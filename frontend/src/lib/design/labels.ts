// Chữ mô tả một mục của bản thiết kế cho người đọc: tên, nằm ở đâu.
import { standsAlone } from "./blockGroups";
import { isInside, roomOfDoor } from "./geometry";
import type { BanThietKe, CauTruc, Cua, EditorForm, HCN, Mai, MatDung, SelectedItem, Tang } from "./types";
import { formatNumber, uncapitalize } from "../format";

export const metres = (x: number) => `${formatNumber(x, 2)} m`;
export const sizeText = (h: HCN) => `${formatNumber(h.rong, 2)} × ${formatNumber(h.sau, 2)} m`;

function optionLabel(form: EditorForm, muc: string, fieldKey: string, value: string): string {
  const f = form.muc[muc]?.truong.find((t) => t.khoa === fieldKey);
  return f?.lua_chon?.find(([v]) => v === value)?.[1] ?? value;
}

/** "tầng 1–2" theo thứ tự tầng trên mặt đất (người đọc nhớ số tầng hơn mã tầng); tầng hầm gọi theo tên. */
export function storeyText(design: BanThietKe, a: string, b?: string): string {
  const basements = design.tang.filter((t) => t.ham).length;
  const numberOf = (id: string) => design.tang.findIndex((t) => t.id === id) - basements + 1;
  const nameOf = (id: string) => {
    const t = design.tang.find((x) => x.id === id);
    return t?.ham ? uncapitalize(t.ten) : `tầng ${numberOf(id)}`;
  };
  if (!b || a === b) return nameOf(a);
  const isBasement = (id: string) => design.tang.find((t) => t.id === id)?.ham;
  return isBasement(a) || isBasement(b) ? `${nameOf(a)}–${nameOf(b)}` : `tầng ${numberOf(a)}–${numberOf(b)}`;
}

/** "mặt trước · tầng 2–7": mặt nhà và các tầng vách kính / lam chạy qua (trống thì theo khối, bỏ tầng hầm). */
export function facadeText(x: MatDung, design: BanThietKe, form: EditorForm, muc: string): string {
  const block = design.khoi.find((v) => v.id === x.khoi);
  const order = design.tang.map((t) => t.id);
  let a = x.tu_tang ?? block?.tu_tang;
  if (!x.tu_tang && block) a = design.tang.slice(order.indexOf(block.tu_tang)).find((t) => !t.ham)?.id ?? block.tu_tang;
  const b = x.den_tang ?? block?.den_tang;
  const side = `mặt ${uncapitalize(optionLabel(form, muc, "canh", x.canh)).replace(/ \(.*\)$/, "")}`;
  return a && b ? `${side} · ${storeyText(design, a, b)}` : side;
}

/** Cao độ sàn của tầng so với ±0.00 (tầng hầm âm). */
function floorLevel(design: BanThietKe, t: Tang): number {
  const below = design.tang.slice(0, design.tang.indexOf(t)).reduce((a, x) => a + x.cao_m, 0);
  return below - design.tang.filter((x) => x.ham).reduce((a, x) => a + x.cao_m, 0);
}

export function doorName(c: Cua, form: EditorForm): string {
  return `${form.ten_loai_cua[c.loai] ?? "Cửa"} ${c.id}`;
}

export function roofName(r: Mai, form: EditorForm): string {
  return `${form.ten_kieu_mai[r.kieu ?? "chop"] ?? "Mái"} ${r.id}`;
}

export const craneText = (c: CauTruc) => `khối ${c.khoi} · nhịp ${c.nhip ?? 1}`;

/** Tên mục đang chọn. */
export function itemTitle({ muc, it }: SelectedItem, form: EditorForm): string {
  switch (muc) {
    case "cua":
      return doorName(it, form);
    case "mai":
      return roofName(it, form);
    case "khoi":
      return `Khối ${it.id}`;
    case "cot":
      return `Cột ${it.id}`;
    case "bac":
      return `Bậc tam cấp ${it.id}`;
    case "doc_xe":
      return `Dốc xe ${it.id}`;
    case "cau_truc":
      return `Cầu trục ${it.id}`;
    case "khu_dat":
      return "Khu đất";
    case "phong_cach":
      return "Phong cách";
    case "gia_dinh":
      return "Điều agent tự quyết";
    case "ket_cau":
      return "Kết cấu sơ bộ";
    default:
      return "ten" in it ? it.ten : it.id;
  }
}

/** Dòng phụ dưới tên mục: nằm ở đâu trong nhà. */
export function locationText({ muc, it }: SelectedItem, design: BanThietKe, form: EditorForm): string {
  const storeyName = (id: string) => design.tang.find((t) => t.id === id)?.ten ?? id;
  switch (muc) {
    case "cua": {
      const room = roomOfDoor(design, it);
      const side = `cạnh ${uncapitalize(optionLabel(form, "cua", "canh", it.canh))}`;
      return room ? [storeyName(room.tang), room.ten, side].join(" · ") : side;
    }
    case "phong": {
      const kind = uncapitalize(optionLabel(form, "phong", "loai", it.loai));
      return `${storeyName(it.tang)} · ${kind} · ${formatNumber(it.hcn.rong * it.hcn.sau, 1)} m²`;
    }
    case "ban_cong":
    case "cot":
      return storeyName(it.tang);
    case "mai":
      return `Đặt trên ${storeyText(design, it.tren_tang)}`;
    case "doc_xe":
      return `Từ sân xuống ${storeyText(design, it.tang)}`;
    case "vach_kinh":
    case "lam":
      return `Khối ${it.khoi} · ${facadeText(it, design, form, muc)}`;
    case "cau_truc":
      return `Chạy dọc ${craneText(it)} · ray cao ${metres(it.cao_ray_m ?? 7)}`;
    case "khoi": {
      const room = standsAlone(it) && design.phong.find((p) => p.tang === it.tu_tang && isInside(p.hcn, it.hcn));
      return room ? `${room.ten} (nhà phụ đứng rời)` : `Từ ${storeyText(design, it.tu_tang, it.den_tang)}`;
    }
    case "tang":
      return `Sàn ở cao độ ${formatNumber(floorLevel(design, it), 2)} m`;
    case "khu_dat":
      return "Kích thước lô và cao độ sân";
    default:
      return "";
  }
}
