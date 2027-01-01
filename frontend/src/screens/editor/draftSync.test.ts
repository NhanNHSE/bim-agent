import { expect, it } from "vitest";
import { DraftSync } from "./draftSync";

/** Máy chủ giả: câu trả lời về theo thứ tự do bài thử chọn. */
function setUp() {
  const shown: string[] = [];
  const loads: ((x: string) => void)[] = [];
  const sync = new DraftSync<string>(
    () => new Promise((resolve) => loads.push(resolve)), (x) => shown.push(x), (e) => shown.push(e.message));
  const save = () => {
    let answer!: (x: string) => void;
    const done = sync.change(() => new Promise<string>((r) => (answer = r)), (x, newest) => newest && shown.push(x));
    return { answer: (x: string) => { answer(x); return done; } };
  };
  const settle = () => new Promise((r) => setTimeout(r));
  return { shown, loads, sync, save, settle };
}

it("việc khác xong đúng lúc đang lưu: bản vừa lưu vẫn hiện, rồi mới tải lại", async () => {
  const { shown, loads, sync, save, settle } = setUp();
  const saving = save();
  void sync.reload();
  loads[0]("bản tải giữa chừng");
  await settle();
  expect(shown).toEqual([]);
  expect(sync.busy).toBe(true);
  await saving.answer("bản vừa lưu");
  expect(shown).toEqual(["bản vừa lưu"]);
  loads[1]("bản đầy đủ");
  await settle();
  expect(shown).toEqual(["bản vừa lưu", "bản đầy đủ"]);
});

it("tải lại bắt đầu trước khi lưu, về sau khi lưu xong: không đè bản cũ lên, tải lần nữa", async () => {
  const { shown, loads, sync, save, settle } = setUp();
  void sync.reload();
  await save().answer("bản vừa lưu");
  loads[0]("bản cũ");
  await settle();
  expect(shown).toEqual(["bản vừa lưu"]);
  loads[1]("bản đầy đủ");
  await settle();
  expect(shown.at(-1)).toBe("bản đầy đủ");
});

it("lưu liền tay hai lần: chỉ hiện câu trả lời của lần sau", async () => {
  const { shown, save } = setUp();
  const [first, second] = [save(), save()];
  await second.answer("lần hai");
  await first.answer("lần một");
  expect(shown).toEqual(["lần hai"]);
});
