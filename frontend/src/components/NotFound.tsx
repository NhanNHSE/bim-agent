// Màn báo không có trang hay không mở được dự án.
import { Link } from "../router";

export function NotFound({ title = "Không có trang này", detail }: { title?: string; detail?: string }) {
  return (
    <main className="trang-giua">
      <h1>{title}</h1>
      <p className="chu-phu">{detail ?? "Đường dẫn có thể đã cũ hoặc dự án đã bị xoá."}</p>
      <Link href="/" className="nut" style={{ alignSelf: "flex-start" }}>
        Về trang đầu
      </Link>
    </main>
  );
}
