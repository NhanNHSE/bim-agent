// Bong bóng lời của người dùng trong hội thoại; dài quá thì thu gọn.
import { useState } from "react";

export function UserMessage({ description }: { description: string }) {
  const [expanded, setExpanded] = useState(false);
  const long = description.length > 360;
  return (
    <div className="bong-nguoi">
      <p className={long && !expanded ? "cat-bot" : undefined}>{description}</p>
      {long && (
        <button type="button" className="nut-chu" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}>
          {expanded ? "Thu gọn" : "Xem đủ mô tả"}
        </button>
      )}
    </div>
  );
}
