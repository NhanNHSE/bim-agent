// Các nút thêm, nhân bản, chia, gộp, xoá của mục đang chọn. Mỗi việc là hàm thuần: đọc bản thiết kế, trả một lô thao
// tác và mục nên chọn sau đó; không làm được thì trả lời giải thích.
import { addBalcony, addSupportColumn, copyBalcony, copyColumn } from "./balconies";
import { addDoor, copyDoor, isExteriorDoor } from "./doors";
import { roomOfDoor } from "./geometry";
import { findItem, groundStoreyId } from "./items";
import { storeyText } from "./labels";
import { deleteOp, type ActionResult } from "./ops";
import { deleteRoom, mergeableRooms, mergeRooms, splitRoom } from "./rooms";
import { addSteps, copySteps } from "./steps";
import { addFacade, addRoof, copyStorey, deleteBlock, deleteStorey, hasRoof } from "./storeys";
import type { BanThietKe } from "./types";

export type ItemAction = { label: string; run: () => ActionResult; danger?: boolean };

/** Các việc làm được với mục đang chọn (nút trên ô sửa). Xoá luôn đứng cuối. */
export function itemActions(design: BanThietKe, itemKey: string): ItemAction[] {
  const item = findItem(itemKey, design);
  if (!item) return [];
  const { muc, it } = item;
  const deleteAction = (section: string, parent: string): ItemAction => ({
    label: "Xoá",
    danger: true,
    run: () => ({ ops: [deleteOp(section, itemKey)], select: parent }),
  });
  switch (muc) {
    case "tang":
      return [
        ...(it.ham ? [] : [{ label: "Thêm tầng giống vậy ở trên", run: () => copyStorey(design, it.id) }]),
        ...(it.ham || it.giong_tang
          ? []
          : [
              {
                label: it.id === groundStoreyId(design) ? "Thêm sảnh" : "Thêm ban công",
                run: () => addBalcony(design, it.id),
              },
            ]),
        { label: "Xoá tầng", danger: true, run: () => deleteStorey(design, it.id) },
      ];
    case "phong": {
      const mergeable = mergeableRooms(design, it);
      const deleteThis: ItemAction = {
        label: mergeable.length ? "Xoá, để trống chỗ" : "Xoá phòng",
        danger: true,
        run: () => deleteRoom(design, it),
      };
      const mergeActions = mergeable.map((q) => ({
        label: `Gộp vào ${q.ten}`,
        danger: true,
        run: () => mergeRooms(design, it, q),
      }));
      if (it.loai === "thang_may") return [...mergeActions, deleteThis];
      return [
        { label: "Thêm cửa sổ", run: () => addDoor(design, it, "cua_so") },
        { label: "Thêm cửa đi", run: () => addDoor(design, it, "cua_di") },
        ...(it.loai === "thang" ? [] : [{ label: "Chia đôi phòng", run: () => splitRoom(design, it) }]),
        ...mergeActions,
        deleteThis,
      ];
    }
    case "cua": {
      const onGround = roomOfDoor(design, it)?.tang === groundStoreyId(design);
      const opensToYard = it.loai === "cua_di" && onGround && isExteriorDoor(design, it);
      return [
        { label: "Nhân bản", run: () => copyDoor(design, it) },
        ...(opensToYard ? [{ label: "Thêm bậc trước cửa", run: () => addSteps(design, it) }] : []),
        deleteAction("cua", it.phong),
      ];
    }
    case "ban_cong":
      return [
        { label: "Nhân bản", run: () => copyBalcony(design, it) },
        ...(it.co_san === false ? [] : [{ label: "Thêm cột đỡ", run: () => addSupportColumn(design, it) }]),
        deleteAction("ban_cong", it.tang),
      ];
    case "cot":
      return [{ label: "Nhân bản", run: () => copyColumn(design, it) }, deleteAction("cot", it.tang)];
    case "bac":
      return [{ label: "Nhân bản", run: () => copySteps(design, it) }, deleteAction("bac", "_khu_dat")];
    case "khoi":
      return [
        { label: "Thêm vách kính", run: () => addFacade(design, it, "vach_kinh") },
        { label: "Thêm lam che nắng", run: () => addFacade(design, it, "lam") },
        ...(hasRoof(design, it)
          ? []
          : [{ label: `Thêm mái trên ${storeyText(design, it.den_tang)}`, run: () => addRoof(design, it) }]),
        ...(design.khoi.length > 1 ? [{ label: "Xoá khối", danger: true, run: () => deleteBlock(design, it) }] : []),
      ];
    case "mai":
    case "doc_xe":
      return [deleteAction(muc, "_khu_dat")];
    case "vach_kinh":
    case "lam":
    case "cau_truc":
      return [deleteAction(muc, it.khoi)];
    default:
      return [];
  }
}
