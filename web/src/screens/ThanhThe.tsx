// Thanh thẻ của màn kết quả và màn bản vẽ. Mỗi thẻ là một đường dẫn (/du-an/<mã>/<thẻ>) nên nút lùi của trình duyệt
// và đường dẫn gửi cho người khác đều mở đúng thẻ.
import { useEffect, useRef } from "react";
import type { The } from "../lib/du-an";
import { Link } from "../router";

const THE: [The, string][] = [
  ["", "3D"],
  ["anh", "Ảnh render"],
  ["ban-ve", "Bản vẽ 2D"],
  ["khoi-luong", "Khối lượng & chi phí"],
  ["bao-cao", "Báo cáo kiểm tra"],
];

export function duongThe(ma: string, t: The): string {
  return `/du-an/${encodeURIComponent(ma)}${t ? `/${t}` : ""}`;
}

export default function ThanhThe({ ma, the }: { ma: string; the: The }) {
  const nav = useRef<HTMLElement>(null);
  // điện thoại: thanh thẻ cuộn ngang, đưa thẻ đang mở vào giữa (chỉ cuộn ngang, không kéo trang)
  useEffect(() => {
    const n = nav.current;
    const a = n?.querySelector<HTMLElement>('[aria-current="page"]');
    if (n && a && n.scrollWidth > n.clientWidth) n.scrollLeft = a.offsetLeft - (n.clientWidth - a.offsetWidth) / 2;
  }, [the]);
  return (
    <nav ref={nav} aria-label="Các loại kết quả" className="thanh-the">
      {THE.map(([t, ten]) => (
        <Link key={t} href={duongThe(ma, t)} aria-current={t === the ? "page" : undefined}>
          {ten}
        </Link>
      ))}
    </nav>
  );
}
