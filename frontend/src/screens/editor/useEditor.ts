// Dữ liệu và việc của màn chuyên sâu: tải bản thiết kế, mục đang chọn, lưu bản nháp, hoàn tác từng bước, bỏ bản nháp.
import { useEffect, useRef, useState } from "react";
import { ApiError, errorText, getJson, projectApi, sendJson } from "../../api";
import { findItem, itemFromElement, storeyOf, stripCopySuffix } from "../../lib/design/items";
import { undoOps } from "../../lib/design/ops";
import type { BanThietKe, DesignState, EditorData, EditorForm } from "../../lib/design/types";
import type { Project } from "../../lib/project/types";
import type { FieldError, SaveEdits } from "./save";

const MAX_UNDO = 50;
const ON_PLAN = ["tang", "phong", "cua", "cot", "ban_cong"]; // mục vẽ được trên mặt bằng kéo thả

let formPromise: Promise<EditorForm> | null = null;
const loadForm = () => (formPromise ??= getJson<EditorForm>("/api/khuon-mau"));

/** Mục đang chọn nằm trong đường dẫn (?chon=…): tải lại trang hay mở từ hình 3D vẫn đúng mục. Không thêm lịch sử
 * trình duyệt mỗi lần bấm cây (nút lùi vẫn về màn trước). */
function useUrlSelection(): [string | null, (key: string) => void] {
  const [selection, setSelection] = useState(() => new URLSearchParams(location.search).get("chon"));
  const select = (key: string) => {
    history.replaceState(null, "", `${location.pathname}?chon=${encodeURIComponent(key)}`);
    setSelection(key);
  };
  return [selection, select];
}

/** Lời giải thích khi mục trong đường dẫn không có trong bản thiết kế nên màn này mở mục khác. */
function redirectNote(element: string, target: string | null, design: BanThietKe): string {
  if (target && stripCopySuffix(element, design) !== element)
    return `${element} là bản sao ở tầng điển hình; đang mở mục gốc ở tầng mẫu. Sửa mục này là sửa mọi tầng giống tầng mẫu.`;
  if (target) return `${element} do máy tự sinh từ bản thiết kế nên không sửa trực tiếp; đang mở mục sinh ra nó.`;
  return `Không tìm thấy ${element} trong bản thiết kế (có thể là cấu kiện máy tự sinh). Chọn mục ở cây bên trái.`;
}

/** Ctrl+Z ngoài ô nhập thì gọi `action` (bản mới nhất ở lần vẽ gần nhất). */
function useUndoShortcut(action: () => void): void {
  const latest = useRef(action);
  latest.current = action;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.key.toLowerCase() !== "z") return;
      if (target.closest("input, textarea, select")) return;
      e.preventDefault();
      latest.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

export function useEditor(project: Project) {
  const projectId = project.ma;
  const [form, setForm] = useState<EditorForm | null>(null);
  const [data, setData] = useState<EditorData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [undoStack, setUndoStack] = useState<BanThietKe[]>([]); // các bản trước mỗi lần sửa
  const [urlSelection, setUrlSelection] = useUrlSelection();
  const latestSelection = useRef(urlSelection);
  latestSelection.current = urlSelection;
  const lastRequest = useRef(0); // chỉ nhận câu trả lời mới nhất (sửa liền tay hai ô, hay tải lại đúng lúc đang lưu)
  const saving = useRef(0);

  useEffect(() => {
    loadForm().then(setForm, (e: Error) => setError(e.message));
  }, []);

  // tải lại khi dự án có phiên bản hay việc mới (không theo bản nháp: bản nháp đổi do chính màn này)
  const lastJob = project.viec[project.viec.length - 1];
  const reloadKey = `${project.ket_qua?.phien_ban}|${project.phien_ban}|${project.viec.length}|${lastJob?.trang_thai}`;
  useEffect(() => {
    const request = ++lastRequest.current;
    getJson<EditorData>(projectApi(projectId, "chuyen-sau")).then(
      (loaded) => {
        if (request === lastRequest.current && saving.current === 0) setData(loaded);
      },
      (e: Error) => setError(e.message),
    );
  }, [projectId, reloadKey]);

  // bản gốc đã đổi: các bước cũ không còn áp được
  useEffect(() => setUndoStack([]), [projectId, project.phien_ban, project.ket_qua?.phien_ban]);

  const state = data?.thiet_ke ?? null;
  const design = state?.ban_thiet_ke ?? null;
  // mục mở từ hình 3D có thể là cấu kiện máy tự sinh (tường, phào…): đổi sang mục sinh ra nó
  const selected = (() => {
    if (!design) return null;
    if (urlSelection && findItem(urlSelection, design)) return urlSelection;
    if (urlSelection) return itemFromElement(urlSelection, design);
    return design.tang[0]?.id ?? "_khu_dat";
  })();
  const section = design && selected ? findItem(selected, design)?.muc : undefined;
  const viewedStorey = section && ON_PLAN.includes(section) ? (storeyOf(design!, selected!) ?? selected) : null;

  useEffect(() => {
    if (!design || !urlSelection || findItem(urlSelection, design)) return;
    const target = itemFromElement(urlSelection, design);
    setNote(redirectNote(urlSelection, target, design));
    setUrlSelection(target ?? design.tang[0]?.id ?? "_khu_dat");
  }, [design, urlSelection]); // setUrlSelection chỉ ghi đường dẫn và trạng thái, không cần theo dõi

  /** Gửi yêu cầu đổi bản nháp rồi hiện bản máy chủ trả về. `onSaved` chạy cùng lượt vẽ với dữ liệu mới. */
  const requestDraft = async (method: "PUT" | "DELETE", body: object, onSaved?: (saved: DesignState) => void) => {
    const request = ++lastRequest.current;
    const saved = await sendJson<DesignState>(projectApi(projectId, "nhap"), body, method);
    if (request === lastRequest.current) setData((x) => (x ? { ...x, thiet_ke: saved } : x));
    onSaved?.(saved);
  };

  const save: SaveEdits = async (ops, selectAfter, movableDoors = [], onSaved) => {
    const selectionAtStart = latestSelection.current;
    saving.current++;
    try {
      await requestDraft("PUT", { thao_tac: ops, keo: movableDoors }, (saved) => {
        setUndoStack((stack) => [...stack.slice(1 - MAX_UNDO), design!]);
        if (saved.ban_thiet_ke) onSaved?.(saved.ban_thiet_ke);
        // trong lúc lưu mà người dùng đã sang mục khác thì ở yên đó
        if (selectAfter && latestSelection.current === selectionAtStart) selectItem(selectAfter);
      });
      return null;
    } catch (e) {
      const fieldErrors = e instanceof ApiError ? ((e.details.loi_truong ?? []) as FieldError[]) : [];
      return fieldErrors.length ? fieldErrors : errorText(e);
    } finally {
      saving.current--;
    }
  };

  const undo = async () => {
    const previous = undoStack.at(-1);
    if (!design || !previous || saving.current) return;
    saving.current++;
    try {
      await requestDraft("PUT", { thao_tac: undoOps(design, previous) }, (saved) => {
        setUndoStack((stack) => stack.slice(0, -1));
        // mục đang chọn vừa được thêm ở bước bị hoàn tác thì không còn nữa
        const { current } = latestSelection;
        if (current && saved.ban_thiet_ke && !findItem(current, saved.ban_thiet_ke))
          setUrlSelection(viewedStorey ?? saved.ban_thiet_ke.tang[0].id);
      });
    } catch (e) {
      setError(errorText(e));
    } finally {
      saving.current--;
    }
  };

  const discardDraft = async () => {
    setUndoStack([]);
    try {
      await requestDraft("DELETE", {});
    } catch (e) {
      setError(errorText(e));
    }
  };

  const selectItem = (key: string) => {
    setNote(null);
    setUrlSelection(key);
  };

  useUndoShortcut(() => {
    if (!state?.khoa) void undo();
  });

  return {
    form, data, design, selected, viewedStorey, error, note, save, discardDraft, selectItem,
    undo: undoStack.length ? undo : null,
  };
}
