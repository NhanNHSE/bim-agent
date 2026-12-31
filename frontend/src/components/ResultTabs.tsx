// Thanh thẻ của màn kết quả và màn bản vẽ. Mỗi thẻ là một đường dẫn (/du-an/<mã>/<thẻ>) nên nút lùi của trình duyệt
// và đường dẫn gửi cho người khác đều mở đúng thẻ.
import { useEffect, useRef } from "react";
import type { ResultTab } from "../lib/project/status";
import { Link } from "../router";

const TABS: [ResultTab, string][] = [
  ["", "3D"],
  ["anh", "Ảnh render"],
  ["ban-ve", "Bản vẽ 2D"],
  ["khoi-luong", "Khối lượng & chi phí"],
  ["bao-cao", "Báo cáo kiểm tra"],
];

export function tabPath(projectId: string, t: ResultTab): string {
  return `/du-an/${encodeURIComponent(projectId)}${t ? `/${t}` : ""}`;
}

export default function ResultTabs({ projectId, tab }: { projectId: string; tab: ResultTab }) {
  const nav = useRef<HTMLElement>(null);
  // điện thoại: thanh thẻ cuộn ngang, đưa thẻ đang mở vào giữa (chỉ cuộn ngang, không kéo trang)
  useEffect(() => {
    const n = nav.current;
    const a = n?.querySelector<HTMLElement>('[aria-current="page"]');
    if (n && a && n.scrollWidth > n.clientWidth) n.scrollLeft = a.offsetLeft - (n.clientWidth - a.offsetWidth) / 2;
  }, [tab]);
  return (
    <nav ref={nav} aria-label="Các loại kết quả" className="thanh-the">
      {TABS.map(([t, label]) => (
        <Link key={t} href={tabPath(projectId, t)} aria-current={t === tab ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
