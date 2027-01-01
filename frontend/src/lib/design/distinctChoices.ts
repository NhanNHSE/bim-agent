// Các cách làm của một nút việc mà cho ra cùng một hình thì chỉ đưa người dùng chọn một.
import { spanOnLine } from "./doors";
import { isHorizontal, roomOfDoor, sideLine } from "./geometry";
import { previewDesign, type Choice, type Edit } from "./ops";
import type { BanThietKe, HCN } from "./types";

export type Option = { label: string; edit: Edit };

/** Bỏ cách làm cho ra đúng hình của cách đứng trước nó, vd bản soi gương của khối vốn đã đối xứng. */
export function distinctChoices(design: BanThietKe, options: Option[]): Choice[] {
  const seen = new Set<string>();
  return options.filter(({ edit }) => {
    const picture = drawn(previewDesign(design, edit.ops));
    return !seen.has(picture) && seen.add(picture);
  }).map(({ label, edit }) => ({ label, run: () => edit }));
}

/** Những gì thấy trên mặt bằng, không kể mã và tên. */
function drawn(design: BanThietKe): string {
  const place = (h: HCN) => [h.x, h.y, h.rong, h.sau].map((v) => v.toFixed(2));
  const doors = (design.cua ?? []).map((c) => {
    const p = roomOfDoor(design, c)!;
    const line = sideLine(p.hcn, c.canh);
    const span = spanOnLine(design, c, p.tang, isHorizontal(c.canh), line)!;
    return [p.tang, c.loai, c.mau, isHorizontal(c.canh), ...[line, ...span].map((v) => v.toFixed(2))];
  });
  const items = [
    ...design.khoi.map((k) => [k.tu_tang, k.den_tang, ...place(k.hcn)]),
    ...design.phong.map((p) => [p.tang, p.loai, ...place(p.hcn)]),
    ...[...(design.ban_cong ?? []), ...(design.bac ?? [])].map((x) => place(x.hcn)),
    ...doors,
  ];
  return items.map((x) => x.join(" ")).sort().join("\n");
}
