// Lịch sử phiên bản: so sánh, quay lại.
import { useEffect, useState } from "react";
import { errorText, getJson, projectApi, sendJson } from "../../api";
import type { DesignState, DesignVersion } from "../../lib/design/types";

function VersionDiff({ projectId, a, b }: { projectId: string; a: number; b: number }) {
  const [changes, setChanges] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getJson<{ thay_doi: string[] }>(projectApi(projectId, `so-sanh/${a}/${b}`)).then(
      (r) => setChanges(r.thay_doi),
      (e: Error) => setError(e.message),
    );
  }, [projectId, a, b]);
  if (error) return <p className="loi-o">{error}</p>;
  if (!changes) return <p className="chu-phu nho">Đang so sánh…</p>;
  return (
    <div className="so-sanh">
      <span className="chu-phu nho-hon">
        Từ phiên bản {a} tới bản đang dùng ({b}):
      </span>
      {changes.length ? (
        <ul className="ds-thay-doi">
          {changes.slice(0, 12).map((t, i) => (
            <li key={i}>{t}</li>
          ))}
          {changes.length > 12 && <li>… và {changes.length - 12} thay đổi khác</li>}
        </ul>
      ) : (
        <span className="nho">Hai bản giống nhau.</span>
      )}
    </div>
  );
}

export function VersionHistory({ projectId, versions, state }: {
  projectId: string;
  versions: DesignVersion[];
  state: DesignState;
}) {
  const [showAll, setShowAll] = useState(false);
  const [comparing, setComparing] = useState<number | null>(null);
  const [sending, setSending] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const mainVersions = versions.filter((v) => v.da_giao || v.hien_tai);
  const shown = showAll ? versions : mainVersions;
  const revertTo = async (n: number) => {
    setSending(n);
    setError(null);
    try {
      await sendJson(projectApi(projectId, "quay-lai"), { phien_ban: n });
    } catch (e) {
      setError(errorText(e));
    } finally {
      setSending(null);
    }
  };
  return (
    <section className="the khoi lich-su" aria-labelledby="tieu-de-lich-su">
      <h2 id="tieu-de-lich-su">Lịch sử phiên bản</h2>
      {state.nhap && (
        <div className="ban-nhap">
          <span className="chu-dam-ten">Bản nháp · đang sửa</span>
          <span className="nho">
            {state.nhap.thay_doi.slice(0, 2).join("; ")}
            {state.nhap.thay_doi.length > 2 ? ` và ${state.nhap.thay_doi.length - 2} thay đổi khác` : ""}
          </span>
          <span className="nho-hon chu-canh-bao">Chưa kiểm tra đầy đủ</span>
        </div>
      )}
      {error && <p className="bao-loi">{error}</p>}
      <ol className="ds-phien-ban" reversed>
        {shown.map((v) => (
          <li key={v.so} className={v.hien_tai ? "dang-dung" : undefined}>
            <div className="hang-giua">
              <span className="chu-dam-ten">
                Phiên bản {v.so}
                {v.hien_tai && <span className="nhan nhan-dat">Đang dùng</span>}
              </span>
              <span className="chu-phu nho-hon">{v.luc}</span>
            </div>
            <span className="nho">{v.noi_dung || "—"}</span>
            <span className="chu-phu nho-hon">
              {[v.ai, v.ket_qua].filter(Boolean).join(" · ")}
              {!v.da_giao && !v.hien_tai ? " · bản trung gian" : ""}
            </span>
            {!v.hien_tai && state.phien_ban && (
              <div className="hang-lien-ket">
                <button
                  type="button"
                  className="nut-chu"
                  aria-expanded={comparing === v.so}
                  onClick={() => setComparing(comparing === v.so ? null : v.so)}
                >
                  So sánh
                </button>
                {v.quay_lai_duoc && (
                  <button type="button" className="nut-chu" disabled={sending !== null} onClick={() => revertTo(v.so)}>
                    {sending === v.so ? "Đang gửi…" : "Quay lại bản này"}
                  </button>
                )}
              </div>
            )}
            {comparing === v.so && state.phien_ban && (
              <VersionDiff projectId={projectId} a={v.so} b={state.phien_ban} />
            )}
          </li>
        ))}
      </ol>
      {versions.length > mainVersions.length && (
        <button type="button" className="nut-chu" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
          {showAll
            ? "Chỉ hiện các bản đã giao"
            : `Hiện cả ${versions.length - mainVersions.length} bản trung gian của agent`}
        </button>
      )}
      <span className="chu-phu nho-hon">Quay lại một bản cũ lưu thành phiên bản mới, không xoá bản nào.</span>
    </section>
  );
}
