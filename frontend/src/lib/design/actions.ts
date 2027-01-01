// Các nút thêm, nhân bản, chia, gộp, xoá của mục đang chọn. Mỗi việc là hàm thuần: đọc bản thiết kế, trả một lô thao
// tác và mục nên chọn sau đó; có nhiều cách làm thì trả các cách để hỏi, không làm được thì trả lời giải thích.
import { addBlock } from "./addBlock";
import { addBalcony, addSupportColumn, copyBalcony, copyColumn } from "./balconies";
import { addBasement, addRamp } from "./basement";
import { isBasement, standsAlone } from "./blockGroups";
import { copyBlock, copyHouse, hasWiderHouse } from "./copyBlock";
import { addCrane, isHall } from "./cranes";
import { addDoor, copyDoor, isExteriorDoor } from "./doors";
import { isInside, roomOfDoor } from "./geometry";
import { findItem, groundStoreyId } from "./items";
import { storeyText } from "./labels";
import { addRoomInGap, roomGaps } from "./newRooms";
import { deleteOp, type ActionResult, type Choices } from "./ops";
import { addGuardhouse, addParking } from "./outbuildings";
import { deleteRoom, mergeableRooms, mergeRooms, splitRoom } from "./rooms";
import { addSteps, copySteps } from "./steps";
import { addFacade, addRoof, copyStorey, deleteBlock, deleteStorey, hasRoof } from "./storeys";
import type { BanThietKe } from "./types";

export type ItemAction = { label: string; run: () => ActionResult | Choices; danger?: boolean };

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
    case "tang": {
      const isGround = it.id === groundStoreyId(design);
      const canDig = isGround && !design.tang.some((t) => t.ham) && !design.khoi.some((k) => k.thong_tang);
      return [
        ...(it.ham ? [] : [{ label: "Thêm tầng giống vậy ở trên", run: () => copyStorey(design, it.id) }]),
        ...(it.ham || it.giong_tang
          ? []
          : [
              {
                label: isGround ? "Thêm sảnh" : "Thêm ban công",
                run: () => addBalcony(design, it.id),
              },
            ]),
        ...(roomGaps(design, it.id).length
          ? [{ label: "Thêm phòng vào chỗ trống", run: () => addRoomInGap(design, it.id) }]
          : []),
        ...(canDig ? [{ label: "Thêm tầng hầm", run: () => addBasement(design) }] : []),
        ...(it.ham ? [{ label: "Thêm dốc xe", run: () => addRamp(design, it.id) }] : []),
        { label: "Xoá tầng", danger: true, run: () => deleteStorey(design, it.id) },
      ];
    }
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
      const outbuilding = design.khoi.find((k) => standsAlone(k) && isInside(k.hcn, it.hcn) && k.tu_tang === it.tang);
      if (outbuilding) // bỏ riêng phòng thì còn lại cái vỏ rỗng
        return [
          ...(it.ho ? [] : [{ label: "Thêm cửa sổ", run: () => addDoor(design, it, "cua_so") }]),
          { label: "Xoá nhà phụ này", danger: true, run: () => deleteBlock(design, outbuilding) },
        ];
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
    case "khoi": {
      const deleteThis: ItemAction[] =
        design.khoi.length > 1 ? [{ label: "Xoá khối", danger: true, run: () => deleteBlock(design, it) }] : [];
      if (isBasement(design, it))
        return [{ label: "Thêm dốc xe", run: () => addRamp(design, it.tu_tang) }, ...deleteThis];
      const addRoofAction = hasRoof(design, it)
        ? []
        : [{ label: `Thêm mái trên ${storeyText(design, it.den_tang)}`, run: () => addRoof(design, it) }];
      if (standsAlone(it))
        return [{ label: "Nhân bản khối", run: () => copyBlock(design, it) }, ...addRoofAction, ...deleteThis];
      return [
        { label: "Thêm khối bên cạnh", run: () => addBlock(design, it) },
        { label: "Nhân bản khối", run: () => copyBlock(design, it) },
        ...(hasWiderHouse(design, it) ? [{ label: "Nhân bản cả nhà", run: () => copyHouse(design, it) }] : []),
        ...(isHall(design, it) ? [{ label: "Thêm cầu trục", run: () => addCrane(design, it) }] : []),
        { label: "Thêm vách kính", run: () => addFacade(design, it, "vach_kinh") },
        { label: "Thêm lam che nắng", run: () => addFacade(design, it, "lam") },
        ...addRoofAction,
        ...deleteThis,
      ];
    }
    case "khu_dat":
      return [
        { label: "Thêm nhà bảo vệ", run: () => addGuardhouse(design) },
        { label: "Thêm nhà xe", run: () => addParking(design) },
      ];
    case "mai":
    case "doc_xe":
      return [deleteAction(muc, "_khu_dat")];
    case "cau_truc": {
      const hall = design.khoi.find((k) => k.id === it.khoi);
      return [
        ...(hall ? [{ label: "Thêm cầu trục ở nhịp khác", run: () => addCrane(design, hall) }] : []),
        deleteAction(muc, it.khoi),
      ];
    }
    case "vach_kinh":
    case "lam":
      return [deleteAction(muc, it.khoi)];
    default:
      return [];
  }
}
