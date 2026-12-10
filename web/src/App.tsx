import type { ReactNode } from "react";
import { Link, match, usePath } from "./router";
import BatDau from "./screens/BatDau";
import DuAnMan from "./screens/DuAn";

function Logo() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
      <path d="M4 13 L14 5 L24 13 V24 H4 Z" fill="none" stroke="#1F5FBF" strokeWidth="2" strokeLinejoin="round" />
      <path d="M11 24 V17 H17 V24" fill="none" stroke="#1F5FBF" strokeWidth="2" />
    </svg>
  );
}

export type DuAnDauTrang = { tieuDe: string; nhan?: string; kieu?: string; phai?: ReactNode };

/** Đầu trang. Trong một dự án thì thay thanh điều hướng bằng đường dẫn "BIM Agent / tên dự án" và nhãn trạng thái. */
export function DauTrang({ path, duAn }: { path: string; duAn?: DuAnDauTrang }) {
  return (
    <header className="dau-trang">
      <Link href="/" className="thuong-hieu">
        <Logo />
        BIM Agent
      </Link>
      {duAn ? (
        <>
          <span aria-hidden="true" className="gach">
            /
          </span>
          <span className="ten-du-an">{duAn.tieuDe}</span>
          {duAn.nhan && <span className={`nhan nhan-${duAn.kieu ?? "trung"}`}>{duAn.nhan}</span>}
          <div className="gian" />
          {duAn.phai ?? <span className="ghi-chu">Tiến độ được lưu sau mỗi bước</span>}
        </>
      ) : (
        <>
          <nav aria-label="Điều hướng chính">
            <Link href="/#du-an" aria-current={path === "/" ? "page" : undefined}>
              Dự án của tôi
            </Link>
            <Link href="/#cach-hoat-dong">Cách hoạt động</Link>
          </nav>
          <div className="gian" />
          <span className="ghi-chu">Chạy trên máy của bạn · localhost</span>
        </>
      )}
    </header>
  );
}

export function KhongCo({ tieuDe = "Không có trang này", ta }: { tieuDe?: string; ta?: string }) {
  return (
    <main className="trang-giua">
      <h1>{tieuDe}</h1>
      <p className="chu-phu">{ta ?? "Đường dẫn có thể đã cũ hoặc dự án đã bị xoá."}</p>
      <Link href="/" className="nut" style={{ alignSelf: "flex-start" }}>
        Về trang đầu
      </Link>
    </main>
  );
}

export default function App() {
  const path = usePath();
  let p;
  if (match("/", path)) {
    return (
      <>
        <DauTrang path={path} />
        <BatDau />
      </>
    );
  }
  // cùng một DuAnMan (cùng key) cho mọi thẻ của dự án: đổi thẻ không mở lại kết nối hay tải lại hình 3D
  if ((p = match("/du-an/:ma", path) ?? match("/du-an/:ma/:the", path)))
    return <DuAnMan key={p.ma} ma={p.ma} the={p.the} />;
  return (
    <>
      <DauTrang path={path} />
      <KhongCo />
    </>
  );
}
