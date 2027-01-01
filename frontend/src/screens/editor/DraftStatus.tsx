// Kết quả kiểm tra nhanh của bản nháp và thanh dựng lại / huỷ thay đổi.
import { useState } from "react";
import { errorText, projectApi, sendJson } from "../../api";
import type { DesignState, Finding, QuickCheck } from "../../lib/design/types";
import { capitalize, upperCase } from "../../lib/format";

function FindingRow({ f }: { f: Finding }) {
  return (
    <article className={`van-de${f.muc === "loi" ? "" : " van-de-canh-bao"}`}>
      <span className="loai-van-de">{upperCase(f.nhom_ten)}</span>
      <span className="chi-tiet-van-de">{capitalize(f.noi_dung)}</span>
    </article>
  );
}

export function QuickCheckPanel({ check, hasDraft, itemKey }: {
  check: QuickCheck;
  hasDraft: boolean;
  itemKey: string;
}) {
  const isNew = (f: Finding) =>
    check.moi.some((m) => m.ma === f.ma && m.doi_tuong.join() === f.doi_tuong.join());
  const itemFindings = check.phat_hien.filter((f) => f.doi_tuong.includes(itemKey) && !isNew(f));
  const { loi, canh_bao } = check.dem;
  const summary = loi + canh_bao === 0 ? "không có vấn đề." : `${loi} lỗi, ${canh_bao} cảnh báo.`;
  return (
    <div className="khung-kiem" role="status" aria-live="polite">
      {!check.dung_duoc && (
        <p className="bao-loi">
          <strong>Chưa dựng được:</strong> bản nháp còn lỗi dữ liệu. Sửa lại thông số theo lời báo dưới đây hoặc huỷ
          thay đổi.
        </p>
      )}
      {check.moi.length > 0 ? (
        <>
          <span className="chu-dam nho">{hasDraft ? "Thay đổi của bạn làm phát sinh:" : "Vấn đề:"}</span>
          {check.moi.slice(0, 5).map((f, i) => (
            <FindingRow key={i} f={f} />
          ))}
          {check.moi.length > 5 && <span className="chu-phu nho">… và {check.moi.length - 5} vấn đề khác.</span>}
          {check.dung_duoc && (
            <span className="chu-phu nho">
              Bạn vẫn dựng được với các vấn đề này; báo cáo sẽ ghi lại, agent không tự sửa thay bạn.
            </span>
          )}
        </>
      ) : (
        <p className="bao-dat">
          {hasDraft
            ? "Kiểm tra nhanh trên bản nháp: không phát sinh vấn đề mới."
            : `Kiểm tra nhanh trên bản thiết kế: ${summary}`}
        </p>
      )}
      {check.het.length > 0 && (
        <p className="bao-dat">
          Đã hết {check.het.length} vấn đề: {check.het.slice(0, 3).map((f) => capitalize(f.noi_dung)).join("; ")}
          {check.het.length > 3 ? "…" : ""}
        </p>
      )}
      {itemFindings.length > 0 && (
        <details className="van-de-muc">
          <summary>Vấn đề sẵn có ở mục này ({itemFindings.length})</summary>
          {itemFindings.map((f, i) => (
            <FindingRow key={i} f={f} />
          ))}
        </details>
      )}
    </div>
  );
}

const SHOWN_CHANGES = 8; // thêm hay nhân bản cả khối sinh vài chục dòng; phần sau gập lại để nút dựng không bị đẩy xuống

function ChangeList({ changes }: { changes: string[] }) {
  const rows = (list: string[]) => list.map((t, i) => <li key={i}>{t}</li>);
  // thừa một, hai dòng thì hiện luôn, gập lại không gọn hơn
  const shown = changes.length <= SHOWN_CHANGES + 2 ? changes.length : SHOWN_CHANGES;
  return (
    <>
      <ul className="ds-thay-doi">{rows(changes.slice(0, shown))}</ul>
      {changes.length > shown && (
        <details className="van-de-muc">
          <summary>Xem thêm {changes.length - shown} thay đổi</summary>
          <ul className="ds-thay-doi">{rows(changes.slice(shown))}</ul>
        </details>
      )}
    </>
  );
}

export function DraftBar({ projectId, state, onDiscard }: {
  projectId: string;
  state: DesignState;
  onDiscard: () => Promise<void>;
}) {
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const draft = state.nhap!;
  const build = async () => {
    setSending(true);
    setError(null);
    try {
      await sendJson(projectApi(projectId, "nhap/dung"), {});
    } catch (e) {
      setError(errorText(e));
    } finally {
      setSending(false);
    }
  };
  return (
    <section className="thanh-nhap" aria-labelledby="tieu-de-nhap">
      <h2 id="tieu-de-nhap" className="nho-hon">
        Thay đổi chưa dựng ({draft.thay_doi.length})
      </h2>
      <ChangeList changes={draft.thay_doi} />
      {draft.cu && (
        <p className="luu-y">
          Bản nháp này sửa từ phiên bản {draft.tu_ban}, nhưng sau đó đã có phiên bản {state.phien_ban}. Dựng bản nháp sẽ thay
          những gì phiên bản {state.phien_ban} đã đổi.
        </p>
      )}
      {error && <p className="bao-loi">{error}</p>}
      <div className="hang-nut-lon">
        <button
          type="button"
          className="nut nut-chinh-nho"
          disabled={!state.kiem_tra?.dung_duoc || sending}
          onClick={build}
        >
          {sending ? "Đang gửi…" : "Kiểm tra đầy đủ và dựng lại"}
        </button>
        <button
          type="button"
          className={`nut${confirming ? " nut-do" : ""}`}
          onClick={async () => {
            if (!confirming) return setConfirming(true);
            await onDiscard();
            setConfirming(false);
          }}
          onBlur={() => setConfirming(false)}
        >
          {confirming ? `Bấm lần nữa để bỏ ${draft.thay_doi.length} thay đổi` : "Huỷ thay đổi"}
        </button>
        <span className="chu-phu nho">Dựng lại khoảng 1 phút, không gọi AI; máy chạy một việc nặng mỗi lúc.</span>
      </div>
    </section>
  );
}
