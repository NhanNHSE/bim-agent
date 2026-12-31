// Đầu trang: logo, điều hướng, hoặc tên và trạng thái dự án đang mở.
import type { ReactNode } from "react";
import { Link } from "../router";

function Logo() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
      <path d="M4 13 L14 5 L24 13 V24 H4 Z" fill="none" stroke="#1F5FBF" strokeWidth="2" strokeLinejoin="round" />
      <path d="M11 24 V17 H17 V24" fill="none" stroke="#1F5FBF" strokeWidth="2" />
    </svg>
  );
}

export type HeaderProject = { title: string; label?: string; kind?: string; right?: ReactNode };

/** Đầu trang. Trong một dự án thì thay thanh điều hướng bằng đường dẫn "BIM Agent / tên dự án" và nhãn trạng thái. */
export function Header({ path, project }: { path: string; project?: HeaderProject }) {
  return (
    <header className="dau-trang">
      <Link href="/" className="thuong-hieu">
        <Logo />
        BIM Agent
      </Link>
      {project ? (
        <>
          <span aria-hidden="true" className="gach">
            /
          </span>
          <h1 className="ten-du-an">{project.title}</h1>
          {project.label && <span className={`nhan nhan-${project.kind ?? "trung"}`}>{project.label}</span>}
          <div className="gian" />
          {project.right ?? <span className="ghi-chu">Tiến độ được lưu sau mỗi bước</span>}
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
