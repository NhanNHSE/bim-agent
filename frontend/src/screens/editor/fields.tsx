// Các loại ô nhập: số, chữ, chọn một, chọn nhiều, bật tắt. Lưu khi rời ô hoặc nhấn Enter, Esc thì bỏ.
import { useEffect, useState } from "react";
import { parseNumber, rangeError } from "../../lib/design/fields";
import type { FormField } from "../../lib/design/types";
import { capitalize, formatNumber } from "../../lib/format";

const numberText = (v: unknown) => (typeof v === "number" ? formatNumber(v, 3) : "");

function fieldLabel(f: FormField): string {
  return f.don_vi ? `${f.nhan} (${f.don_vi})` : f.nhan;
}

export function NumberField({ f, v, id, error, save }: {
  f: FormField;
  v: unknown;
  id: string;
  error?: string;
  save: (x: unknown) => Promise<string | null>;
}) {
  const [text, setText] = useState(numberText(v));
  const [localError, setLocalError] = useState<string | null>(null);
  useEffect(() => setText(numberText(v)), [v]);
  const commit = async () => {
    const x = parseNumber(text);
    if (x === undefined) return setLocalError("Gõ một số, ví dụ 1,6");
    if (x === null && !f.trong) return setLocalError("Cần một số");
    if (x !== null) {
      const problem = rangeError(x, f);
      if (problem) return setLocalError(problem);
    }
    setLocalError(null);
    if (x === (v ?? null)) return setText(numberText(v));
    setLocalError(await save(x));
  };
  const shownError = localError ?? error;
  return (
    <div className="o-truong">
      <label htmlFor={id}>{fieldLabel(f)}</label>
      <input
        id={id}
        inputMode="decimal"
        autoComplete="off"
        value={text}
        placeholder={f.trong?.split(" (")[0]}
        aria-invalid={shownError ? true : undefined}
        aria-describedby={shownError ? `${id}-loi` : f.trong ? `${id}-goi-y` : undefined}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          if (e.key === "Escape") {
            setText(numberText(v));
            setLocalError(null);
          }
        }}
      />
      {shownError ? (
        <span id={`${id}-loi`} className="loi-o">
          {shownError}
        </span>
      ) : (
        f.trong && (
          <span id={`${id}-goi-y`} className="goi-y-o">
            Để trống: {f.trong}
          </span>
        )
      )}
    </div>
  );
}

export function TextField({ f, v, id, error, save }: {
  f: FormField;
  v: unknown;
  id: string;
  error?: string;
  save: (x: unknown) => Promise<string | null>;
}) {
  const [text, setText] = useState(String(v ?? ""));
  const [localError, setLocalError] = useState<string | null>(null);
  useEffect(() => setText(String(v ?? "")), [v]);
  const commit = async () => {
    const t = text.trim();
    if (!t) return setLocalError("Không để trống");
    setLocalError(null);
    if (t === v) return;
    setLocalError(await save(t));
  };
  const shownError = localError ?? error;
  return (
    <div className="o-truong">
      <label htmlFor={id}>{f.nhan}</label>
      <input
        id={id}
        autoComplete="off"
        value={text}
        aria-invalid={shownError ? true : undefined}
        aria-describedby={shownError ? `${id}-loi` : undefined}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          if (e.key === "Escape") setText(String(v ?? ""));
        }}
      />
      {shownError && (
        <span id={`${id}-loi`} className="loi-o">
          {shownError}
        </span>
      )}
    </div>
  );
}

export function SelectField({
  f,
  v,
  id,
  options,
  error,
  save,
}: {
  f: FormField;
  v: unknown;
  id: string;
  options: [string, string][];
  error?: string;
  save: (x: unknown) => Promise<string | null>;
}) {
  const [localError, setLocalError] = useState<string | null>(null);
  const shownError = localError ?? error;
  const isUnknown = !options.some(([k]) => k === v) && !(f.trong && v == null); // giá trị không có trong danh sách
  return (
    <div className="o-truong">
      <label htmlFor={id}>{f.nhan}</label>
      <select
        id={id}
        value={String(v ?? "")}
        aria-invalid={shownError ? true : undefined}
        aria-describedby={shownError ? `${id}-loi` : undefined}
        onChange={async (e) => setLocalError(await save(e.target.value === "" && f.trong ? null : e.target.value))}
      >
        {f.trong && <option value="">{capitalize(f.trong)}</option>}
        {isUnknown && <option value={String(v ?? "")}>{String(v ?? "")}</option>}
        {options.map(([k, n]) => (
          <option key={k} value={k}>
            {n}
          </option>
        ))}
      </select>
      {shownError && (
        <span id={`${id}-loi`} className="loi-o">
          {shownError}
        </span>
      )}
    </div>
  );
}

export function MultiField({
  f,
  v,
  id,
  options,
  save,
}: {
  f: FormField;
  v: unknown;
  id: string;
  options: [string, string][];
  save: (x: unknown) => Promise<string | null>;
}) {
  const chosen = Array.isArray(v) ? (v as string[]) : null;
  const [error, setError] = useState<string | null>(null);
  const toggle = async (k: string, on: boolean) => {
    const before = chosen ?? [];
    const after = on ? [...before, k].filter((x, i, a) => a.indexOf(x) === i) : before.filter((x) => x !== k);
    setError(await save(after));
  };
  return (
    <fieldset className="o-truong o-nhieu" aria-describedby={error ? `${id}-loi` : undefined}>
      <legend>{f.nhan}</legend>
      {options.length === 0 && <span className="goi-y-o">Không có lựa chọn nào.</span>}
      <div className="hang-hop">
        {options.map(([k, n]) => (
          <label key={k} className="hop-chon">
            <input
              type="checkbox"
              checked={chosen?.includes(k) ?? false}
              onChange={(e) => toggle(k, e.target.checked)}
            />
            {n}
          </label>
        ))}
      </div>
      {f.trong &&
        (chosen === null ? (
          <span className="goi-y-o">Đang để tự động: {f.trong}</span>
        ) : (
          <button type="button" className="nut-chu" onClick={async () => setError(await save(null))}>
            Về tự động ({f.trong})
          </button>
        ))}
      {error && (
        <span id={`${id}-loi`} className="loi-o">
          {error}
        </span>
      )}
    </fieldset>
  );
}

export function ToggleField({ f, v, id, save }: {
  f: FormField;
  v: unknown;
  id: string;
  save: (x: unknown) => Promise<string | null>;
}) {
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="o-truong o-bat">
      <label className="hop-chon" htmlFor={id}>
        <input
          id={id}
          type="checkbox"
          checked={v === undefined ? f.khoa === "co_san" : v === true}
          onChange={async (e) => setError(await save(e.target.checked))}
        />
        {f.nhan}
      </label>
      {error && <span className="loi-o">{error}</span>}
    </div>
  );
}
