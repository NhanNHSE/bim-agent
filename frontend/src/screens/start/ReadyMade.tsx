// Màn 1, phần "Bắt đầu từ bản có sẵn": căn mẫu và file bản thiết kế.
import { useEffect, useRef, useState } from "react";
import { errorText, getJson, postFile, sendJson, type SampleHouse } from "../../api";
import { navigate } from "../../router";

/** Bắt đầu không cần agent: mở một căn mẫu đã duyệt, hoặc mở lại file bản thiết kế đã lưu. */
export function ReadyMade() {
  const [samples, setSamples] = useState<SampleHouse[]>([]);
  const [opening, setOpening] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    getJson<SampleHouse[]>("/api/can-mau").then(setSamples, (e: Error) => setError(e.message));
  }, []);
  const open = async (key: string, create: () => Promise<{ ma: string }>) => {
    setOpening(key);
    setError(null);
    try {
      navigate(`/du-an/${(await create()).ma}`);
    } catch (e) {
      setError(errorText(e));
      setOpening(null);
    }
  };
  return (
    <section id="co-san" aria-labelledby="tieu-de-co-san" className="co-san">
      <div className="hang-giua">
        <h2 id="tieu-de-co-san">Bắt đầu từ bản có sẵn</h2>
        <button
          type="button"
          className="nut nut-nho"
          disabled={opening !== null}
          onClick={() => fileInput.current?.click()}
        >
          {opening === "file" ? "Đang mở…" : "Mở file bản thiết kế"}
        </button>
        <input
          ref={fileInput}
          type="file"
          accept=".json,application/json"
          hidden
          aria-label="Chọn file bản thiết kế"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = ""; // chọn lại đúng file đó lần nữa vẫn nhận
            if (f) open("file", () => postFile<{ ma: string }>("/api/du-an/tu-file", f));
          }}
        />
      </div>
      <p className="chu-phu nho">
        Không cần agent, không gọi AI: mở một căn mẫu rồi tự sửa phòng, cửa, vật liệu ở chế độ chuyên sâu; bản vẽ và chi phí
        xuất đủ như thường. File bản thiết kế (.json) tải ở mục “Tải về” của mỗi dự án, chép sang máy khác mở lại được.
      </p>
      {error && (
        <p className="bao-loi" role="alert">
          {error}
        </p>
      )}
      <div className="luoi-3">
        {samples.map((m) => (
          <button
            key={m.ma}
            type="button"
            className="the the-du-an the-mau"
            disabled={opening !== null}
            onClick={() => open(m.ma, () => sendJson<{ ma: string }>("/api/du-an/tu-mau", { ma: m.ma }))}
          >
            <span className="anh">
              <img src={m.anh} alt="" loading="lazy" />
            </span>
            <span className="noi-dung">
              <span className="ten">{m.ten}</span>
              <span className="chu-phu nho-hon">{opening === m.ma ? "Đang mở…" : m.ta}</span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}
