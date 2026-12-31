// Hình minh hoạ ở màn chuyên sâu: mặt bằng tầng (tô mục đang chọn) và mặt đứng một cửa. Vẽ thẳng từ bản thiết kế
// (bản nháp) nên đổi số là hình đổi ngay, trước cả khi dựng lại mô hình.
import type { BanThietKe, Cua, HCN } from "../lib/thiet-ke";
import { so } from "../lib/so";

const NHAN = "#1F5FBF";
const NET = "#3B3F46";
const NET_NHAT = "#9AA3AF";

/** Mép cửa trên mặt bằng: đoạn thẳng trên cạnh của phòng. */
export function doanCua(h: HCN, c: Cua): [number, number, number, number] {
  const dai = c.canh === "truoc" || c.canh === "sau" ? h.rong : h.sau;
  const tam = c.cach_m ?? dai / 2;
  const a = tam - c.rong_m / 2;
  const b = tam + c.rong_m / 2;
  if (c.canh === "truoc") return [h.x + a, h.y, h.x + b, h.y];
  if (c.canh === "sau") return [h.x + a, h.y + h.sau, h.x + b, h.y + h.sau];
  if (c.canh === "trai") return [h.x, h.y + a, h.x, h.y + b];
  return [h.x + h.rong, h.y + a, h.x + h.rong, h.y + b];
}

export function tangCua(bt: BanThietKe, id: string): string | undefined {
  const c = (bt.cua ?? []).find((x) => x.id === id);
  if (c) return bt.phong.find((p) => p.id === c.phong)?.tang;
  return (
    bt.phong.find((p) => p.id === id)?.tang ??
    (bt.ban_cong ?? []).find((b) => b.id === id)?.tang ??
    (bt.cot ?? []).find((b) => b.id === id)?.tang ??
    (bt.mai ?? []).find((r) => r.id === id)?.tren_tang
  );
}

/** Mặt bằng một tầng nhìn từ trên, đường ở phía dưới hình. Tô xanh mục đang chọn và ghi kích thước của nó. */
export function MatBang({ bt, chon }: { bt: BanThietKe; chon: string }) {
  const tang = tangCua(bt, chon) ?? (bt.tang.some((t) => t.id === chon) ? chon : bt.tang[0]?.id);
  const tenTang = bt.tang.find((t) => t.id === tang)?.ten ?? "";
  const i = bt.tang.findIndex((t) => t.id === tang);
  const { rong_m: W, dai_m: D } = bt.khu_dat;
  const Y = (y: number) => D - y; // đường (y = 0) ở dưới
  const r = (h: HCN) => ({ x: h.x, y: Y(h.y + h.sau), width: h.rong, height: h.sau });
  const coChu = Math.max(W, D) / 34;
  const khoi = bt.khoi.filter((k) => {
    const a = bt.tang.findIndex((t) => t.id === k.tu_tang);
    const b = bt.tang.findIndex((t) => t.id === k.den_tang);
    return a <= i && i <= b;
  });
  const phong = bt.phong.filter((p) => p.tang === tang);
  const banCong = (bt.ban_cong ?? []).filter((b) => b.tang === tang);
  const cot = (bt.cot ?? []).filter((c) => c.tang === tang);
  const cua = (bt.cua ?? []).filter((c) => phong.some((p) => p.id === c.phong));
  const bac = i === 0 ? (bt.bac ?? []) : [];
  const mai = (bt.mai ?? []).filter((m) => m.id === chon);
  const k = bt.khoi.find((x) => x.id === chon);

  const hcnTo: HCN | null =
    [...phong, ...banCong, ...bac, ...mai, ...(k ? [k] : [])].find((x) => x.id === chon)?.hcn ?? null;
  const laKhuDat = chon === "_khu_dat";
  const cuaChon = cua.find((c) => c.id === chon);
  const cotChon = cot.find((c) => c.id === chon);

  const ten = [
    laKhuDat ? `khu đất ${so(W, 2)} × ${so(D, 2)} m` : "",
    hcnTo ? `mục đang chọn ${so(hcnTo.rong, 2)} × ${so(hcnTo.sau, 2)} m` : "",
  ]
    .filter(Boolean)
    .join(", ");
  const le = coChu * 2.2;
  return (
    <figure className="minh-hoa">
      <svg
        viewBox={`${-le} ${-le} ${W + 2 * le} ${D + 3.2 * le}`}
        role="img"
        aria-label={`Mặt bằng ${tenTang.toLocaleLowerCase("vi-VN")}${ten ? `, ${ten}` : ""}`}
      >
        <rect x={0} y={0} width={W} height={D} fill="#FAFAF7" stroke={laKhuDat ? NHAN : NET_NHAT}
          strokeWidth={laKhuDat ? 2 : 1} strokeDasharray={laKhuDat ? undefined : "4 3"} vectorEffect="non-scaling-stroke" />
        {bac.map((b) => (
          <rect key={b.id} {...r(b.hcn)} fill="#EEEAE1" stroke={NET_NHAT} vectorEffect="non-scaling-stroke" />
        ))}
        {banCong.map((b) => (
          <rect key={b.id} {...r(b.hcn)} fill="#F4F1EA" stroke={NET_NHAT} strokeDasharray="3 2" vectorEffect="non-scaling-stroke" />
        ))}
        {khoi.map((x) => (
          <rect key={x.id} {...r(x.hcn)} fill="#FFFFFF" stroke={NET} strokeWidth={2} vectorEffect="non-scaling-stroke" />
        ))}
        {phong.map((p) => (
          <g key={p.id}>
            <rect {...r(p.hcn)} fill="none" stroke={NET_NHAT} vectorEffect="non-scaling-stroke" />
            {p.hcn.rong > coChu * 4 && p.hcn.sau > coChu * 1.6 && (
              <text x={p.hcn.x + p.hcn.rong / 2} y={Y(p.hcn.y + p.hcn.sau / 2)} fontSize={coChu} textAnchor="middle"
                dominantBaseline="middle" fill="#5A6170">
                {p.ten.length > p.hcn.rong / (coChu * 0.55) ? `${p.ten.slice(0, Math.max(3, Math.floor(p.hcn.rong / (coChu * 0.55)) - 1))}…` : p.ten}
              </text>
            )}
          </g>
        ))}
        {cot.map((c) => (
          <circle key={c.id} cx={c.x} cy={Y(c.y)} r={(c.duong_kinh_m ?? 0.32) / 2} fill={c.id === chon ? NHAN : NET} />
        ))}
        {cua.map((c) => {
          const p = phong.find((x) => x.id === c.phong)!;
          const [x1, y1, x2, y2] = doanCua(p.hcn, c);
          return (
            <line key={c.id} x1={x1} y1={Y(y1)} x2={x2} y2={Y(y2)} stroke={c.id === chon ? NHAN : "#7D8593"}
              strokeWidth={c.id === chon ? 6 : 3.5} strokeLinecap="butt" vectorEffect="non-scaling-stroke" />
          );
        })}
        {hcnTo && (
          <rect {...r(hcnTo)} fill="rgba(31,95,191,0.14)" stroke={NHAN} strokeWidth={2.5} vectorEffect="non-scaling-stroke" />
        )}
        {mai.map((m) => {
          const v = m.vuon_m ?? 0.8;
          const h = { x: m.hcn.x - v, y: m.hcn.y - v, rong: m.hcn.rong + 2 * v, sau: m.hcn.sau + 2 * v };
          return <rect key={m.id} {...r(h)} fill="none" stroke={NHAN} strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />;
        })}
        {hcnTo && (
          <text x={hcnTo.x + hcnTo.rong / 2} y={Y(hcnTo.y + hcnTo.sau) - coChu * 0.6} fontSize={coChu} textAnchor="middle"
            fill={NHAN} fontWeight={600}>
            {`${so(hcnTo.rong, 2)} × ${so(hcnTo.sau, 2)} m`}
          </text>
        )}
        {(cuaChon || cotChon) && (
          <text x={W / 2} y={-coChu * 0.9} fontSize={coChu} textAnchor="middle" fill={NHAN} fontWeight={600}>
            {cuaChon ? `${cuaChon.id} rộng ${so(cuaChon.rong_m, 2)} m` : `${cotChon!.id} Ø ${so(cotChon!.duong_kinh_m ?? 0.32, 2)} m`}
          </text>
        )}
        <text x={W / 2} y={D + coChu * 1.9} fontSize={coChu} textAnchor="middle" fill="#5A6170">
          Đường · mặt tiền
        </text>
      </svg>
      <figcaption>
        {laKhuDat ? "Khu đất và mặt bằng tầng 1" : `Mặt bằng ${tenTang.toLocaleLowerCase("vi-VN")}`}, nhìn từ trên; đường ở phía dưới
      </figcaption>
    </figure>
  );
}

const VOM: Record<string, number | null> = { vom: null, vom_thap: 0.22, chu_nhat: 0, vom_go: null, go: 0, kinh: 0, vom_kinh: null };

/** Mặt đứng một cửa nhìn từ ngoài: hình lỗ cửa theo mẫu, kích thước rộng, cao và bệ cửa. */
export function MatDungCua({ c }: { c: Cua }) {
  const be = c.be_cua_m ?? (c.loai === "cua_so" ? 0.9 : 0);
  const ti = VOM[c.mau] ?? 0;
  const vom = ti === null ? c.rong_m / 2 : c.rong_m * ti;
  const k = 150 / Math.max(c.rong_m * 1.4, c.cao_m + be + 0.3);
  const san = 200;
  const w = c.rong_m * k;
  const x0 = 110 - w / 2;
  const x1 = x0 + w;
  const yb = san - be * k;
  const yt = yb - c.cao_m * k;
  const ys = yt + vom * k; // chân vòm
  const ry = Math.max(vom * k, 0.01);
  const vien = vom > 0 ? `M ${x0} ${yb} L ${x0} ${ys} A ${w / 2} ${ry} 0 0 1 ${x1} ${ys} L ${x1} ${yb} Z` : `M ${x0} ${yb} L ${x0} ${yt} L ${x1} ${yt} L ${x1} ${yb} Z`;
  const go = c.loai === "cua_di" && (c.mau === "go" || c.mau === "vom_go");
  const kinh = "#56768E";
  return (
    <figure className="minh-hoa">
      <svg viewBox="0 0 240 220" role="img"
        aria-label={`Mặt đứng ${c.id}: rộng ${so(c.rong_m, 2)} m, cao ${so(c.cao_m, 2)} m${be ? `, bệ cách sàn ${so(be, 2)} m` : ""}`}>
        <rect x="0" y={san} width="240" height="20" fill="#E4DED2" />
        <line x1="0" y1={san} x2="240" y2={san} stroke={NET} strokeWidth="1.2" />
        <path d={vien} fill={go ? "#8A5A3B" : kinh} stroke={NET} strokeWidth="1.2" />
        {go && c.mau === "vom_go" && vom > 0 && (
          <path d={`M ${x0} ${ys} A ${w / 2} ${ry} 0 0 1 ${x1} ${ys} Z`} fill={kinh} stroke={NET} strokeWidth="0.8" />
        )}
        {go ? (
          <line x1={(x0 + x1) / 2} y1={vom > 0 && c.mau === "vom_go" ? ys : yt} x2={(x0 + x1) / 2} y2={yb} stroke="#5C3A24" strokeWidth="1.2" />
        ) : (
          <>
            <line x1={(x0 + x1) / 2} y1={yt + 2} x2={(x0 + x1) / 2} y2={yb} stroke="#FBFAF6" strokeWidth="2" />
            {c.loai === "cua_so" && <line x1={x0} y1={vom > 0 ? ys : (yt + yb) / 2} x2={x1} y2={vom > 0 ? ys : (yt + yb) / 2} stroke="#FBFAF6" strokeWidth="2" />}
          </>
        )}
        {c.loai === "cua_so" && <rect x={x0 - 5} y={yb} width={w + 10} height="5" fill="#FBFAF6" stroke={NET} strokeWidth="0.8" />}
        <g stroke="#5A6170" strokeWidth="0.8">
          <line x1={x0} y1={yt - 14} x2={x1} y2={yt - 14} />
          <line x1={x0} y1={yt - 19} x2={x0} y2={yt - 9} />
          <line x1={x1} y1={yt - 19} x2={x1} y2={yt - 9} />
          <line x1={x1 + 22} y1={yt} x2={x1 + 22} y2={yb} />
          <line x1={x1 + 17} y1={yt} x2={x1 + 27} y2={yt} />
          <line x1={x1 + 17} y1={yb} x2={x1 + 27} y2={yb} />
          {be > 0 && <line x1={x1 + 22} y1={yb} x2={x1 + 22} y2={san} strokeDasharray="3 2" />}
        </g>
        <g fontSize="11" fill="#3A404B">
          <text x={(x0 + x1) / 2} y={yt - 20} textAnchor="middle">{`${so(c.rong_m, 2)} m`}</text>
          <text x={x1 + 30} y={(yt + yb) / 2 + 4}>{`${so(c.cao_m, 2)} m`}</text>
          {be > 0 && <text x={x1 + 30} y={(yb + san) / 2 + 4}>{`${so(be, 2)} m`}</text>}
        </g>
      </svg>
      <figcaption>Mặt đứng cửa trên tường, nhìn từ ngoài</figcaption>
    </figure>
  );
}
