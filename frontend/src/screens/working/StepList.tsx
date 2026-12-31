// Danh sách bước của agent.
import type { Step } from "../../lib/project/types";

function StepIcon({ status }: { status: Step["trang_thai"] }) {
  if (status === "xong")
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Đã xong" className="icon-buoc">
        <circle cx="11" cy="11" r="10" fill="#067647" />
        <path
          d="M6.5 11.5 L9.5 14.5 L15.5 8"
          fill="none"
          stroke="#FFFFFF"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  if (status === "loi")
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Chưa được, làm lại" className="icon-buoc">
        <circle cx="11" cy="11" r="10" fill="#B42318" />
        <path d="M11 6 V12.5 M11 15.5 V16" stroke="#FFFFFF" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    );
  if (status === "chay")
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Đang chạy" className="icon-buoc dang-chay">
        <circle cx="11" cy="11" r="9.5" fill="#E8EFFA" stroke="#1F5FBF" strokeWidth="2" />
        <circle cx="11" cy="11" r="4" fill="#1F5FBF" />
      </svg>
    );
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Chưa chạy" className="icon-buoc">
      <circle cx="11" cy="11" r="9.5" fill="none" stroke="#9AA3AF" strokeWidth="2" />
    </svg>
  );
}

export function StepList({ steps }: { steps: Step[] }) {
  if (steps.length === 0) return <p className="chu-phu nho">Agent chưa bắt đầu.</p>;
  return (
    <ol className="ds-buoc">
      {steps.map((b, i) => (
        <li key={i} className={`buoc-${b.trang_thai}`} aria-current={b.trang_thai === "chay" ? "step" : undefined}>
          <StepIcon status={b.trang_thai} />
          <div className="noi-dung-buoc">
            <span className="tieu-de-buoc">{b.tieu_de}</span>
            {b.chi_tiet && <span className="chi-tiet-buoc">{b.chi_tiet}</span>}
          </div>
          {b.luc && <span className="luc">{b.luc.slice(0, 5)}</span>}
        </li>
      ))}
    </ol>
  );
}
