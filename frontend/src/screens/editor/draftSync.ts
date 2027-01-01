// Thứ tự giữa tải lại và lưu bản nháp. Máy chủ bận thì hai câu trả lời về lệch nhau: bản tải về trong lúc đang lưu có thể
// chưa có thay đổi vừa lưu, mà bỏ cả hai thì thay đổi đã lưu lại không hiện.

export class DraftSync<T> {
  private readonly fetchAll: () => Promise<T>;
  private readonly show: (loaded: T) => void;
  private readonly fail: (e: Error) => void;
  private loads = 0;
  private changes = 0;
  private pending = 0;
  private missed = false; // có lần tải lại rơi vào lúc đang lưu

  constructor(fetchAll: () => Promise<T>, show: (loaded: T) => void, fail: (e: Error) => void) {
    this.fetchAll = fetchAll;
    this.show = show;
    this.fail = fail;
  }

  get busy(): boolean {
    return this.pending > 0;
  }

  /** Tải lại toàn bộ. Trùng lúc lưu thì đợi lưu xong rồi tải lần nữa. */
  async reload(): Promise<void> {
    const load = ++this.loads;
    const { changes } = this;
    let loaded: T;
    try {
      loaded = await this.fetchAll();
    } catch (e) {
      return this.fail(e as Error);
    }
    if (load !== this.loads) return;
    if (this.pending) this.missed = true;
    else if (changes !== this.changes) await this.reload();
    else this.show(loaded);
  }

  /** Gửi một thay đổi. `done` nhận câu trả lời; `newest` sai khi đã có thay đổi gửi sau nó. */
  async change<S>(send: () => Promise<S>, done: (saved: S, newest: boolean) => void): Promise<void> {
    const change = ++this.changes;
    this.pending++;
    try {
      const saved = await send();
      done(saved, change === this.changes);
    } finally {
      this.pending--;
      if (!this.pending && this.missed) {
        this.missed = false;
        void this.reload();
      }
    }
  }
}
