// Cây cấu trúc bản thiết kế ở cột trái chế độ chuyên sâu.
import { craneText, doorName, facadeText, metres, roofName, sizeText, storeyText } from "./labels";
import { formatNumber, lowerCase, uncapitalize } from "../format";
import type { BanThietKe, EditorForm, Phong } from "./types";

export type TreeNode = { key: string; label: string; detail?: string; children?: TreeNode[]; link?: string };

const FRAME_NAMES: Record<string, string> = {
  btct: "khung bê tông cốt thép",
  go: "khung gỗ, cột tròn kê chân tảng",
  thep: "khung thép tiền chế, cột kèo chữ I",
};

function roomNode(p: Phong, design: BanThietKe, form: EditorForm): TreeNode {
  const cua = (design.cua ?? []).filter((c) => c.phong === p.id);
  return {
    key: p.id,
    label: p.ten,
    detail: `${formatNumber(p.hcn.rong * p.hcn.sau, 1)} m²`,
    children: cua.length
      ? cua.map((c) => ({
        key: c.id,
        label: doorName(c, form),
        detail: `${formatNumber(c.rong_m, 2)} × ${metres(c.cao_m)}`,
      }))
      : undefined,
  };
}

/** Cây cấu trúc như bản phác: khu đất, khối, tầng (phòng → cửa, ban công, cột), mái, bậc, rồi các mục chung. */
export function designTree(design: BanThietKe, form: EditorForm): TreeNode[] {
  const out: TreeNode[] = [
    {
      key: "_khu_dat",
      label: "Khu đất",
      detail: `${formatNumber(design.khu_dat.rong_m, 2)} × ${metres(design.khu_dat.dai_m)}`,
    },
  ];
  const khoi = design.khoi.map((k) => {
    const bays = k.thong_tang ? " · thông tầng" : k.nhip_x_m?.length ? ` · ${k.nhip_x_m.length} gian` : "";
    return {
      key: k.id,
      label: `Khối ${k.id}`,
      detail: `${sizeText(k.hcn)}${bays} · ${storeyText(design, k.tu_tang, k.den_tang)}`,
    };
  });
  if (khoi.length > 1) out.push({ key: "_khoi", label: "Khối nhà", detail: `${khoi.length} khối`, children: khoi });
  else out.push(...khoi);
  for (const t of design.tang) {
    const phong = design.phong.filter((p) => p.tang === t.id);
    const children: TreeNode[] = [
      ...phong.map((p) => roomNode(p, design, form)),
      ...(design.ban_cong ?? [])
        .filter((b) => b.tang === t.id)
        .map((b) => ({ key: b.id, label: b.ten, detail: sizeText(b.hcn) })),
      ...(design.cot ?? [])
        .filter((c) => c.tang === t.id)
        .map((c) => ({
          key: c.id,
          label: `Cột ${c.id}`,
          detail: `Ø ${metres(c.duong_kinh_m ?? 0.32)}${c.mau === "go" ? " · gỗ" : ""}`,
        })),
    ];
    const sample = t.giong_tang ? design.tang.find((x) => x.id === t.giong_tang) : undefined;
    const detail = sample
      ? `${metres(t.cao_m)} · giống ${lowerCase(sample.ten)}`
      : `${metres(t.cao_m)} · ${phong.length} phòng`;
    out.push({ key: t.id, label: t.ten, detail, children: children.length ? children : undefined });
  }
  for (const r of design.mai ?? []) {
    const edge = r.lan_can === "kinh" ? "lan can kính" : `tường chắn ${metres(r.tuong_chan_m ?? 1.1)}`;
    const shape =
      r.kieu === "bang"
        ? [edge, r.vuon && "vườn"]
        : [
            `dốc ${formatNumber(r.doc_deg ?? 30, 1)}°`,
            r.chong_diem && "chồng diêm",
            r.kieu === "ton" && r.cua_troi && "cửa trời",
          ];
    const detail = [...shape, `trên ${storeyText(design, r.tren_tang)}`].filter(Boolean).join(" · ");
    out.push({ key: r.id, label: roofName(r, form), detail });
  }
  for (const b of design.bac ?? []) out.push({ key: b.id, label: `Bậc tam cấp ${b.id}`, detail: sizeText(b.hcn) });
  for (const d of design.doc_xe ?? [])
    out.push({
      key: d.id,
      label: `Dốc xe ${d.id}`,
      detail: `${sizeText(d.hcn)} · xuống ${storeyText(design, d.tang)}`,
    });
  for (const v of design.vach_kinh ?? [])
    out.push({ key: v.id, label: `Vách kính ${v.id}`, detail: facadeText(v, design, form, "vach_kinh") });
  for (const l of design.lam ?? [])
    out.push({ key: l.id, label: `Lam che nắng ${l.id}`, detail: facadeText(l, design, form, "lam") });
  for (const c of design.cau_truc ?? [])
    out.push({
      key: c.id,
      label: `Cầu trục ${c.id}`,
      detail: `${formatNumber(c.tai_trong_t ?? 5, 1)} tấn · ${craneText(c)}`,
    });
  const goi = design.phong_cach?.goi ?? "tan_co_dien";
  out.push(
    {
      key: "_ket_cau",
      label: "Kết cấu sơ bộ",
      detail: FRAME_NAMES[form.phong_cach.khung?.[goi] ?? "btct"] ?? FRAME_NAMES.btct,
    },
    {
      key: "_phong_cach",
      label: "Phong cách",
      detail: uncapitalize(form.phong_cach.goi.find(([k]) => k === goi)?.[1] ?? goi),
    },
    { key: "_gia_dinh", label: "Điều agent tự quyết", detail: String((design.gia_dinh ?? []).length) },
    { key: "_don_gia", label: "Bảng đơn giá", link: "khoi-luong" },
  );
  return out;
}
