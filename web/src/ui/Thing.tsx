import type { ReactNode } from 'react';

/**
 * Small pictures for tiles and lines (docs/app/design.md, "Pictures"): one everyday thing each, drawn like the large
 * pictures of the areas. Classes: w paper white, l light, m middle, d dark tone of the tab, k black, y the one yellow
 * part; s* the same as a line. Canvas 160 x 120, the thing stands around the middle. Decoration only.
 */

const at = (x: number, y: number, node: ReactNode, r = 0, s = 1) => <g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`}>{node}</g>;

/** A sheet, 44 x 58, with lines. */
const sheet = (
  <>
    <path className="w" d="M0 0h44v58H0z" />
    <path className="l" d="M7 9h18v4H7zM7 18h30v3H7zM7 25h24v3H7z" />
  </>
);

const car = (
  <>
    <path className="w" d="M16 78c0-10 6-14 16-16l20-20c4-4 8-6 14-6h28c6 0 10 2 14 6l16 19c14 2 22 6 22 18v11a4 4 0 0 1-4 4H20a4 4 0 0 1-4-4z" />
    <path className="d" d="M47 60l13-13c2-2 4-3 7-3h10v16zM83 44h11c3 0 5 1 7 3l10 13H83z" />
    <path className="l" d="M16 78h130v6H16z" />
    <circle className="k" cx="46" cy="92" r="14" />
    <circle className="k" cx="116" cy="92" r="14" />
    <circle className="l" cx="46" cy="92" r="6" />
    <circle className="l" cx="116" cy="92" r="6" />
  </>
);

const cross = <path className="d" d="M-4-12h8v8h8v8h-8v8h-8V4h-8v-8h8z" />;

const house = (
  <>
    <path className="w" d="M46 54 80 28l34 26v50H46z" />
    <path className="k" d="M80 18 34 53l6 8 40-31 40 31 6-8z" />
    <path className="l" d="M72 76h18v28H72z" />
  </>
);

const THINGS = {
  // ---- insurance ----
  window: (
    <>
      <path className="w" d="M38 14h74v82H38z" />
      <path className="m" d="M45 21h60v68H45z" />
      <path className="sw" d="M75 21v68M45 55h60" strokeWidth="5" />
      <path className="k" d="m84 62 8 6 9-4-3 10 7 7-10 2-2 10-7-8-10 3 4-9-6-8 9-1z" />
      <circle className="y" cx="124" cy="90" r="16" />
      <path className="sk" d="M111 82c8 2 14 9 14 23M137 80c-7 3-11 7-13 13" strokeWidth="3" />
    </>
  ),
  car: (
    <>
      {car}
      <path className="y" d="M134 66c7 1 11 4 12 10h-12z" />
    </>
  ),
  plaster: at(
    80,
    60,
    <>
      <rect className="w" x="-56" y="-19" width="112" height="38" rx="19" />
      <rect className="y" x="-19" y="-19" width="38" height="38" />
      <path className="k" d="M-10-10h5v5h-5zM5-10h5v5H5zM-10 5h5v5h-5zM5 5h5v5H5z" />
      <path className="l" d="M-42-8h5v5h-5zM-34 3h5v5h-5zM37-8h5v5h-5zM29 3h5v5h-5z" />
    </>,
    -28,
  ),
  lifebuoy: (
    <>
      <circle className="sw" cx="80" cy="60" r="33" strokeWidth="20" />
      <circle className="sy" cx="80" cy="60" r="33" strokeWidth="20" strokeDasharray="26 25.8" strokeDashoffset="13" />
      <path className="sk" d="M50 22c-14 8-20 22-19 38M110 98c14-8 20-22 19-38" strokeWidth="4" />
      <circle className="sd" cx="80" cy="60" r="22" strokeWidth="3" />
    </>
  ),
  chair: (
    <>
      <path className="k" d="M77 74h6v20h-6zM52 96l28-8 28 8v5l-28-7-28 7z" />
      <circle className="k" cx="54" cy="102" r="5" />
      <circle className="k" cx="80" cy="102" r="5" />
      <circle className="k" cx="106" cy="102" r="5" />
      <rect className="w" x="58" y="12" width="44" height="46" rx="9" />
      <rect className="l" x="65" y="19" width="30" height="32" rx="5" />
      <rect className="y" x="50" y="64" width="60" height="12" rx="6" />
      <path className="sd" d="M50 48v14M110 48v14" strokeWidth="6" />
    </>
  ),
  tooth: (
    <>
      <path className="w" d="M80 26c-10-8-36-9-38 17-1 17 8 22 11 37 2 11 3 24 11 24 9 0 6-28 16-28s7 28 16 28c8 0 9-13 11-24 3-15 12-20 11-37-2-26-28-25-38-17z" />
      <path className="y" d="M80 26c-10-8-36-9-38 17 0 5 1 9 2 12 12-7 20 4 36-3 14-6 24 5 36 2 1-3 2-7 2-11-2-26-28-25-38-17z" />
      <path className="l" d="M98 72c6-2 9-8 10-13h6c-1 9-6 16-12 19z" />
    </>
  ),
  bed: (
    <>
      <path className="d" d="M22 28h8v72h-8zM130 50h8v50h-8z" />
      <path className="m" d="M30 78h100v12H30z" />
      <path className="w" d="M30 62h100v18H30z" />
      <rect className="y" x="33" y="46" width="32" height="17" rx="6" />
      <path className="l" d="M70 54h54a6 6 0 0 1 6 6v20H70z" />
      <circle className="k" cx="26" cy="103" r="6" />
      <circle className="k" cx="134" cy="103" r="6" />
      <path className="sk" d="M112 16v34M104 16h16" strokeWidth="4" />
      <path className="w" d="M104 20h16v18l-8 5-8-5z" />
    </>
  ),
  thermometer: (
    <>
      {at(
        66,
        62,
        <>
          <path className="w" d="M-9-48a9 9 0 0 1 18 0v66a17 17 0 1 1-18 0z" />
          <circle className="d" cx="0" cy="32" r="10" />
          <path className="d" d="M-3-24h6v52h-6z" />
          <path className="l" d="M9-40h8v4H9zM9-28h8v4H9zM9-16h8v4H9zM9-4h8v4H9z" />
        </>,
        24,
      )}
      <circle className="y" cx="112" cy="78" r="22" />
      <path className="sk" d="M119 70a10 10 0 1 0 0 16M102 75h13M102 81h11" strokeWidth="3.5" />
    </>
  ),
  suitcase: (
    <>
      <path className="sk" d="M64 34V20h32v14" strokeWidth="6" />
      <rect className="w" x="30" y="34" width="100" height="66" rx="8" />
      <path className="l" d="M44 34h8v66h-8zM108 34h8v66h-8z" />
      <path className="y" d="M66 56h28v28H66z" />
      <path className="k" d="M77 60h6v7h7v6h-7v7h-6v-7h-7v-6h7z" />
    </>
  ),
  wheelchair: (
    <>
      <path className="sk" d="M42 16h14v46h46l8 34h14" strokeWidth="6" />
      <path className="w" d="M56 18h14v36H56z" />
      <path className="y" d="M56 50h52v12H56z" />
      <path className="sd" d="M70 34h32" strokeWidth="6" />
      <circle className="sw" cx="72" cy="76" r="26" strokeWidth="7" />
      <path className="sl" d="M72 52v48M48 76h48M55 59l34 34M89 59 55 93" strokeWidth="2.5" />
      <circle className="k" cx="72" cy="76" r="6" />
      <circle className="k" cx="120" cy="100" r="8" />
    </>
  ),
  bowl: (
    <>
      {at(
        82,
        42,
        <path className="w" d="M-34-6a10 10 0 1 1 8-12c4 2 48 2 52 0a10 10 0 1 1 8 12 10 10 0 1 1-8 12c-4-2-48-2-52 0a10 10 0 1 1-8-12z" transform="translate(0 6)" />,
        -14,
      )}
      <path className="d" d="M40 58h80l14 42H26z" />
      <path className="m" d="M36 58h88v8H36z" />
      <circle className="y" cx="80" cy="83" r="10" />
    </>
  ),
  healthcard: at(
    80,
    60,
    <>
      <rect className="d" x="-50" y="-28" width="108" height="68" rx="8" />
      <rect className="w" x="-56" y="-35" width="108" height="68" rx="8" />
      <rect className="y" x="-46" y="-10" width="24" height="18" rx="3" />
      <path className="sk" d="M-46-1h24M-34-10v18" strokeWidth="2" />
      <path className="m" d="M-46-26h44v7h-44z" />
      <rect className="l" x="20" y="-26" width="23" height="30" rx="3" />
      <path className="l" d="M-46 17h52v5h-52zM14 17h28v5H14z" />
    </>,
    -7,
  ),
  box: (
    <>
      <path className="sd" d="M54 58V34" strokeWidth="4" />
      <path className="m" d="M54 40c-16-2-20-12-20-20 12 0 20 6 20 20zM54 34c0-14 8-20 18-20 2 12-6 20-18 20z" />
      <path className="y" d="M84 32h28v28H84z" />
      <path className="sy" d="M112 38h6a5 5 0 0 1 5 5v2a5 5 0 0 1-5 5h-6" strokeWidth="4" />
      <path className="w" d="M34 56h92v48H34z" />
      <path className="l" d="M26 52h108v12H26z" />
      <path className="d" d="M68 74h24v6H68z" />
    </>
  ),
  sofa: (
    <>
      <path className="sk" d="M130 36v64M120 102h20" strokeWidth="4" />
      <path className="y" d="M120 14h20l8 24h-36z" />
      <rect className="l" x="28" y="42" width="80" height="42" rx="9" />
      <path className="w" d="M26 60a8 8 0 0 1 16 0v14h52V60a8 8 0 0 1 16 0v34H26z" />
      <path className="d" d="M66 50h4v24h-4zM32 94h7v8h-7zM97 94h7v8h-7z" />
    </>
  ),
  scales: (
    <>
      <path className="k" d="M77 18h6v78h-6zM54 96h52v8H54z" />
      <path className="sk" d="M36 32 124 26" strokeWidth="6" />
      <path className="sd" d="m36 34-15 34M36 34l15 34M124 28l-15 28M124 28l15 28" strokeWidth="3" />
      <path className="w" d="M16 66h40a20 16 0 0 1-40 0z" />
      <path className="y" d="M104 55h40a20 16 0 0 1-40 0z" />
      <circle className="w" cx="80" cy="20" r="8" />
    </>
  ),
  crash: (
    <>
      <g transform="translate(-14 6)">{car}</g>
      <path className="y" d="m132 22 6 15 15-6-7 15 13 9-16 3 1 16-12-11-12 9 3-15-15-5 14-7-4-15 12 9z" />
    </>
  ),
  brokenphone: at(
    80,
    60,
    <>
      <rect className="k" x="-27" y="-48" width="54" height="96" rx="9" />
      <rect className="m" x="-21" y="-38" width="42" height="74" rx="2" />
      <path className="sw" d="M-21-20 0-4l21-20M0-4l-8 18 14 22M-8 14l-13 8" strokeWidth="3" />
      <circle className="y" cx="0" cy="-4" r="6" />
    </>,
    10,
  ),
  // ---- work ----
  vest: (
    <>
      <path className="y" d="M48 16h18l14 18 14-18h18l8 30-8 10v48H48V56l-8-10z" />
      <path className="w" d="M48 62h64v10H48zM48 82h64v10H48z" />
      <path className="k" d="M78 34h4v70h-4z" />
      <path className="d" d="M66 16h6l8 11 8-11h6L80 34z" />
    </>
  ),
  washer: (
    <>
      <rect className="w" x="40" y="12" width="80" height="92" rx="7" />
      <path className="l" d="M47 12h66a7 7 0 0 1 7 7v13H40V19a7 7 0 0 1 7-7z" />
      <path className="d" d="M48 19h22v6H48z" />
      <circle className="k" cx="107" cy="22" r="5" />
      <circle className="m" cx="80" cy="67" r="28" />
      <circle className="k" cx="80" cy="67" r="22" />
      <path className="y" d="M60 73c6-14 14 2 21-6s11-3 20-3a22 22 0 0 1-41 9z" />
      <path className="sw" d="M66 57a18 18 0 0 1 10-7" strokeWidth="3" />
    </>
  ),
  megaphone: (
    <>
      <path className="d" d="M50 66h16l8 34H58z" />
      <path className="w" d="M36 46h30l52-28v72L66 68H36a11 11 0 0 1 0-22z" />
      <path className="m" d="M58 46h8v22h-8z" />
      <path className="l" d="M112 21h12v66h-12z" />
      <path className="sy" d="M134 38l12-7M136 54h13M134 70l12 7" strokeWidth="6" />
    </>
  ),
  certificate: (
    <>
      <path className="d" d="M32 26h104v70H32z" />
      <path className="w" d="M26 20h104v70H26z" />
      <path className="sl" d="M33 27h90v56H33z" strokeWidth="3" />
      <path className="k" d="M50 38h56v6H50z" />
      <path className="l" d="M46 52h64v4H46zM46 61h42v4H46z" />
      <path className="m" d="M96 78h9v30l-6-6-6 6V78zM106 78h8v30l-5-6-5 6z" />
      <circle className="y" cx="104" cy="74" r="13" />
    </>
  ),
  cap: (
    <>
      <path className="d" d="M46 58h68v26c-14 14-54 14-68 0z" />
      <path className="w" d="M80 24 146 52 80 80 14 52z" />
      <path className="l" d="m80 80 66-28v5L80 86 14 57v-5z" />
      <path className="sy" d="M80 52l46 10v26" strokeWidth="4" />
      <path className="y" d="M120 86h12l3 18h-18z" />
    </>
  ),
  books: (
    <>
      <path className="d" d="M32 84h92v18H32z" />
      <path className="w" d="M40 88h84v10H40z" />
      <path className="m" d="M40 62h88v18H40z" />
      <path className="w" d="M40 66h80v10H40z" />
      {at(
        44,
        36,
        <>
          <path className="k" d="M0 0h78v18H0z" />
          <path className="w" d="M6 4h72v10H6z" />
          <path className="y" d="M54 4h10v28l-5-5-5 5z" />
        </>,
        -5,
      )}
    </>
  ),
  laptop: (
    <>
      <rect className="k" x="36" y="20" width="88" height="62" rx="6" />
      <path className="w" d="M42 26h76v50H42z" />
      <path className="l" d="M50 34h26v5H50zM50 44h36v4H50zM50 53h30v4H50z" />
      <path className="y" d="M94 34h16v34H94z" />
      <path className="l" d="M22 86h116l6 12H16z" />
      <path className="d" d="M66 86h28v5H66zM16 98h128v4H16z" />
    </>
  ),
  phone: (
    <>
      <rect className="k" x="44" y="12" width="52" height="94" rx="9" />
      <path className="w" d="M50 22h40v72H50z" />
      <path className="l" d="M56 30h20v5H56zM56 40h28v4H56z" />
      <path className="m" d="M56 74h28v12H56z" />
      <path className="sy" d="M106 40a18 18 0 0 1 0 26M116 30a32 32 0 0 1 0 46" strokeWidth="7" />
    </>
  ),
  application: (
    <>
      <path className="d" d="M40 18h44l8 10h36v78H40z" />
      {at(52, 14, sheet, 4, 1.3)}
      <path className="y" d="M86 26h16v20H86z" transform="rotate(4 94 36)" />
      <path className="l" d="M34 44h88v62H34z" />
      <path className="m" d="M34 98h88v8H34z" />
    </>
  ),
  bankcard: at(
    80,
    60,
    <>
      <rect className="d" x="-46" y="-24" width="104" height="66" rx="8" />
      <rect className="w" x="-54" y="-33" width="104" height="66" rx="8" />
      <path className="k" d="M-54-20H50v13H-54z" />
      <rect className="y" x="-44" y="2" width="20" height="15" rx="3" />
      <path className="l" d="M-14 5h36v5h-36zM-14 15h24v5h-24z" />
      <circle className="m" cx="34" cy="18" r="8" />
    </>,
    -8,
  ),
  suit: (
    <>
      <path className="d" d="M46 24 68 12h24l22 12 10 80H36z" />
      <path className="w" d="M66 12h28L80 62z" />
      <path className="y" d="M75 18h10l-2 8 5 26-8 9-8-9 5-26z" />
      <path className="m" d="m66 12-10 14 8 6-4 6 20 26zM94 12l10 14-8 6 4 6-20 26z" />
      <circle className="w" cx="80" cy="80" r="2.5" />
      <circle className="w" cx="80" cy="92" r="2.5" />
    </>
  ),
  plate: (
    <>
      <ellipse className="d" cx="80" cy="66" rx="42" ry="42" />
      <circle className="w" cx="80" cy="62" r="42" />
      <circle className="l" cx="80" cy="62" r="28" />
      <path className="w" d="M62 58c2-12 16-14 24-8s16 6 14 16-12 8-20 12-20-8-18-20z" />
      <circle className="y" cx="80" cy="62" r="9" />
      <path className="sk" d="M22 20v24M28 20v24M34 20v24M28 44v60M136 60v44" strokeWidth="4" />
      <path className="k" d="M134 18c8 4 10 22 8 42h-8z" />
    </>
  ),
  receipts: (
    <>
      {at(38, 34, sheet, -12)}
      {at(80, 24, sheet, 9)}
      {at(
        56,
        30,
        <>
          <path className="w" d="M0 0h48v72l-6-5-6 5-6-5-6 5-6-5-6 5-6-5-6 5z" />
          <path className="k" d="M8 10h22v5H8z" />
          <path className="l" d="M8 22h32v4H8zM8 31h26v4H8z" />
          <path className="y" d="M8 43h32v11H8z" />
        </>,
      )}
    </>
  ),
  toolbox: (
    <>
      <path className="sk" d="M62 42V28h36v14" strokeWidth="6" />
      <path className="sl" d="M46 44 34 16M116 44l10-26" strokeWidth="6" />
      <path className="y" d="M118 8h16l-3 16h-14z" />
      <path className="d" d="M26 10h18v12H26z" />
      <path className="w" d="M28 44h104v58H28z" />
      <path className="m" d="M28 44h104v18H28z" />
      <path className="k" d="M72 56h16v14H72z" />
    </>
  ),
  // ---- home ----
  bucket: (
    <>
      <path className="sk" d="M112 10 96 62" strokeWidth="5" />
      <path className="w" d="M84 58h28l4 14H78z" transform="rotate(16 97 62)" />
      <path className="sd" d="M36 54c0-34 60-34 60 0" strokeWidth="4" />
      <path className="l" d="M30 52h72l-9 52H39z" />
      <path className="m" d="M28 48h76v9H28z" />
      <circle className="w" cx="46" cy="42" r="9" />
      <circle className="w" cx="60" cy="38" r="12" />
      <circle className="w" cx="76" cy="42" r="8" />
      <path className="y" d="M112 78h24v18a8 8 0 0 1-8 8h-8a8 8 0 0 1-8-8z" />
      <path className="k" d="M118 66h12v12h-12zM112 62h20v6h-20z" />
    </>
  ),
  wateringcan: (
    <>
      <path className="sw" d="M100 48c30-14 34 28 2 32" strokeWidth="7" />
      <path className="l" d="M58 78 28 46l6-6 30 24z" />
      <path className="k" d="m20 44 18-14 5 6-18 14z" />
      <path className="w" d="M54 40h50v52H54z" />
      <path className="m" d="M54 40h50v10H54z" />
      <path className="sy" d="M20 60v8M14 74v8M27 66v8M22 84v8" strokeWidth="4" />
      <path className="d" d="M116 104c0-20 8-28 22-30 2 18-6 28-22 30z" />
      <path className="d" d="M14 100h126v4H14z" />
    </>
  ),
  snow: (
    <>
      <path className="w" d="M12 104c4-22 24-30 40-24 10-16 34-14 40 2 14-4 24 6 26 22z" />
      <path className="sk" d="M134 10 92 66" strokeWidth="6" />
      <path className="y" d="m92 54 24 18-20 26a30 30 0 0 1-32-24z" />
      <path className="sw" d="M36 20v16M28 28h16M66 26v12M60 32h12M100 14v12M94 20h12" strokeWidth="3.5" />
    </>
  ),
  stairs: (
    <>
      <path className="w" d="M22 104V84h28V66h28V48h28V30h32v74z" />
      <path className="l" d="M22 84h28v5H22zM50 66h28v5H50zM78 48h28v5H78zM106 30h32v5h-32z" />
      <path className="sk" d="M36 12v50" strokeWidth="5" />
      <path className="y" d="M26 60h20l6 22H20z" />
      <path className="sk" d="M30 70v10M36 70v10M42 70v10" strokeWidth="2.5" />
    </>
  ),
  truck: (
    <>
      <path className="w" d="M14 32h82v58H14z" />
      <path className="d" d="M96 50h26l20 22v18H96z" />
      <path className="l" d="M104 57h15l12 14h-27z" />
      <path className="y" d="M36 46h38v30H36z" />
      <path className="k" d="M52 46h6v12h-6z" />
      <circle className="k" cx="40" cy="93" r="12" />
      <circle className="k" cx="118" cy="93" r="12" />
      <circle className="l" cx="40" cy="93" r="5" />
      <circle className="l" cx="118" cy="93" r="5" />
    </>
  ),
  carebag: (
    <>
      <path className="sk" d="M60 38c0-24 40-24 40 0" strokeWidth="6" />
      <path className="w" d="M34 38h92l8 64H26z" />
      <path className="l" d="M34 38h92l2 14H32z" />
      <circle className="y" cx="80" cy="76" r="18" />
      <g transform="translate(80 76)">{<path className="k" d="M-3.5-10h7v6.5h6.5v7h-6.5V10h-7V3.500h-6.5v-7h6.5z" />}</g>
    </>
  ),
  gloves: (
    <>
      <path className="d" d="M88 102V60l-4-34c0-7 9-7 10 0l3 22V18c0-7 10-7 10 0v30l4-28c1-7 10-6 9 1l-2 32 8-14c4-6 12-1 9 5L120 78v24z" />
      <path className="y" d="M40 102V72L24 44c-3-6 5-11 9-5l9 14-3-32c0-7 9-8 10-1l4 28V16c0-7 10-7 10 0v31l3-23c1-7 11-7 10 0l-4 38v40z" />
      <path className="w" d="M36 92h40v12H36zM84 92h40v12H84z" />
    </>
  ),
  roller: (
    <>
      <path className="y" d="M18 14h46v78c-6 6-8-8-14-2s-10 6-14 0-12 4-18-2z" />
      <rect className="w" x="60" y="14" width="70" height="28" rx="6" />
      <path className="l" d="M60 34h70v2a6 6 0 0 1-6 6H66a6 6 0 0 1-6-6z" />
      <path className="sk" d="M130 28h12v28H98v16" strokeWidth="5" />
      <rect className="d" x="91" y="70" width="14" height="36" rx="5" />
    </>
  ),
  chimney: (
    <>
      <path className="d" d="M10 104 80 56l70 48z" />
      <path className="w" d="M58 44h44v48l-22-15-22 15z" />
      <path className="l" d="M58 56h20v5H58zM82 66h20v5H82z" />
      <path className="k" d="M52 36h56v10H52z" />
      <path className="sk" d="M80 36V20" strokeWidth="4" />
      <path className="sy" d="M80 6v24M69 9l22 18M91 9 69 27M66 18h28" strokeWidth="4" />
    </>
  ),
  heating: (
    <>
      <path className="d" d="M30 94h9v10h-9zM103 94h9v10h-9z" />
      <path className="w" d="M24 36h14v60H24zM42 36h14v60H42zM60 36h14v60H60zM78 36h14v60H78zM96 36h14v60H96z" />
      <path className="l" d="M20 42h100v7H20zM20 82h100v7H20z" />
      <path className="k" d="M120 78h18v14h-18z" />
      <path className="y" d="M130 26c12 14 16 22 10 32a12 12 0 0 1-21-1c-3-8 3-11 4-18 4 3 6 5 6 8 3-6 3-12 1-21z" />
    </>
  ),
  tap: (
    <>
      <path className="d" d="M16 34h12v52H16z" />
      <path className="w" d="M28 48h44c22 0 32 10 32 32H82c0-8-4-12-12-12H28z" />
      <path className="l" d="M80 78h26v8H80z" />
      <path className="k" d="M50 30h8v18h-8zM36 22h36v10H36z" />
      <path className="y" d="M93 90c7 8 9 11 9 14a9 9 0 0 1-18 0c0-3 2-6 9-14z" />
    </>
  ),
  bulb: (
    <>
      <path className="y" d="M80 12a30 30 0 0 1 16 55c-3 3-4 6-4 11H68c0-5-1-8-4-11a30 30 0 0 1 16-55z" />
      <path className="sk" d="M72 76V54l-6-8M88 76V54l6-8M72 54h16" strokeWidth="3" />
      <path className="w" d="M67 80h26v7H67zM67 90h26v7H67z" />
      <path className="k" d="M72 99h16v6H72z" />
      <path className="sw" d="M34 42H22M42 18l-8-8M126 42h12M118 18l8-8" strokeWidth="4" />
    </>
  ),
  floor: (
    <>
      <path className="d" d="M10 100h140v6H10z" />
      <path className="w" d="M12 100 44 48h24L50 100zM54 100 72 48h24l-2 52zM98 100l2-52h24l24 52z" />
      <path className="l" d="m30 71 6-9h22l-4 9zM60 84l4-12h30v12zM99 66v-9h29l4 9z" />
      <path className="y" d="m96 12 40 18-8 18-40-18z" />
      <path className="k" d="m90 6 10 4-14 30-10-4z" />
    </>
  ),
  kitchen: (
    <>
      <path className="w" d="M28 46h104v58H28z" />
      <path className="k" d="M24 40h112v8H24z" />
      <path className="d" d="M72 58h50v36H72z" />
      <path className="y" d="M80 70h34v16H80z" />
      <path className="l" d="M34 54h30v44H34z" />
      <path className="k" d="M56 70h4v12h-4z" />
      <path className="m" d="M82 22h30v18H82z" />
      <path className="sk" d="M112 28h16M88 18h18" strokeWidth="4" />
    </>
  ),
  flats: (
    <>
      <path className="d" d="M92 34h42v70H92z" />
      <path className="w" d="M30 14h66v90H30z" />
      <path className="m" d="M40 26h14v14H40zM72 26h14v14H72zM40 48h14v14H40zM72 70h14v14H72zM40 70h14v14H40z" />
      <path className="y" d="M72 48h14v14H72z" />
      <path className="k" d="M56 84h14v20H56z" />
      <path className="l" d="M104 46h8v10h-8zM118 46h8v10h-8zM104 64h8v10h-8zM118 64h8v10h-8z" />
    </>
  ),
  bricks: (
    <>
      <path className="w" d="M24 84h34v18H24zM62 84h34v18H62zM100 84h34v18h-34zM42 62h34v18H42zM80 62h34v18H80z" />
      <path className="y" d="M60 40h34v18H60z" />
      <path className="l" d="M24 96h34v6H24zM62 96h34v6H62zM100 96h34v6h-34zM42 74h34v6H42zM80 74h34v6H80z" />
      <path className="d" d="m104 34 34-16 4 22-28 6z" />
      <path className="sk" d="m106 38-12-10" strokeWidth="6" />
    </>
  ),
  crane: (
    <>
      <path className="sk" d="M50 104V18M62 104V18M50 18h72M50 30h72M50 46l12-16M50 62l12-16M50 78l12-16M50 94l12-16M62 30l12-12 12 12 12-12 12 12 12-12" strokeWidth="3.5" />
      <path className="d" d="M28 18h22v14H28zM42 100h28v6H42z" />
      <path className="sk" d="M112 30v22" strokeWidth="3" />
      <path className="y" d="M96 52h32v10H96z" />
      <path className="w" d="M84 84h58v20H84z" />
      <path className="l" d="M92 90h12v14H92zM112 90h12v14h-12z" />
    </>
  ),
  wrench: (
    <>
      {at(
        80,
        60,
        <>
          <path className="w" d="M-8-22c-14-6-18-20-10-32l12 10 12-10c8 12 4 26-8 32v52a8 8 0 0 1-6 22 11 11 0 0 1-5-22z" transform="translate(0 6)" />
        </>,
        42,
      )}
      {at(
        80,
        60,
        <>
          <path className="y" d="M-8 6H8v36a8 8 0 0 1-16 0z" />
          <path className="k" d="M-3-40h6V6h-6z" />
        </>,
        -42,
      )}
    </>
  ),
  // ---- health ----
  glasses: (
    <>
      <path className="sk" d="M24 56c-4-20 4-32 18-34M136 56c4-20-4-32-18-34" strokeWidth="6" />
      <circle className="w" cx="50" cy="72" r="26" />
      <circle className="w" cx="110" cy="72" r="26" />
      <path className="y" d="M37 60h20L38 82a22 22 0 0 1-1-22zM97 60h20L98 82a22 22 0 0 1-1-22z" />
      <circle className="sk" cx="50" cy="72" r="26" strokeWidth="6" />
      <circle className="sk" cx="110" cy="72" r="26" strokeWidth="6" />
      <path className="sk" d="M74 66c4-5 8-5 12 0" strokeWidth="6" />
    </>
  ),
  medicine: (
    <>
      <path className="k" d="M56 14h36v16H56z" />
      <path className="l" d="M60 30h28c12 6 16 12 16 24v50H44V54c0-12 4-18 16-24z" />
      <path className="w" d="M44 58h60v32H44z" />
      <g transform="translate(74 74) scale(.8)">{cross}</g>
      {at(
        122,
        94,
        <>
          <path className="y" d="M0-8h12a8 8 0 0 1 0 16H0z" />
          <path className="w" d="M0-8h-12a8 8 0 0 0 0 16H0z" />
        </>,
        -26,
      )}
    </>
  ),
  massage: (
    <>
      <path className="sk" d="m40 66-10 38M56 66l10 38M118 66l-10 38M130 66l10 38" strokeWidth="5" />
      <rect className="w" x="22" y="50" width="120" height="16" rx="8" />
      <rect className="y" x="26" y="36" width="34" height="15" rx="7" />
      <path className="l" d="M74 50c10-12 34-14 56-4v6H74z" />
      <path className="d" d="M108 16h16v22h-16zM112 8h8v8h-8z" />
    </>
  ),
  crutches: (
    <>
      {[-1, 1].map((side) => (
        <g key={side} transform={`translate(${80 + side * 4} 60) rotate(${side * 17})`}>
          <path className="sw" d="M0-46v90" strokeWidth="9" />
          <path className="d" d="M-9-50H9v18H-9z" />
          <path className={side > 0 ? 'sy' : 'sk'} d={`M0-8h${side * 20}`} strokeWidth="9" />
          <path className="k" d="M-7 42H7v10H-7z" />
        </g>
      ))}
    </>
  ),
  doctorcar: (
    <>
      <g transform="translate(-2 6)">{car}</g>
      <circle className="y" cx="122" cy="30" r="18" />
      <g transform="translate(122 30) scale(.85)">
        <path className="k" d="M-4-12h8v8h8v8h-8v8h-8V4h-8v-8h8z" />
      </g>
    </>
  ),
  couch: (
    <>
      <path className="w" d="M20 66h96a10 10 0 0 1 10 10v12H20z" />
      <path className="l" d="M20 60c0-22 14-30 28-28l10 34H20z" />
      <path className="k" d="M26 88h7v14h-7zM112 88h7v14h-7z" />
      <path className="y" d="M34 42c10-6 20-2 22 10l-16 10z" />
      <path className="sd" d="M134 22v82M126 104h16" strokeWidth="4" />
      <path className="d" d="M122 12h24l5 20h-34z" />
    </>
  ),
  vitamins: (
    <>
      <path className="k" d="M56 16h48v16H56z" />
      <path className="w" d="M50 32h60a6 6 0 0 1 6 6v60a6 6 0 0 1-6 6H50a6 6 0 0 1-6-6V38a6 6 0 0 1 6-6z" />
      <path className="m" d="M44 50h72v38H44z" />
      <circle className="y" cx="80" cy="69" r="13" />
      <path className="sw" d="M80 58v22M69 69h22M72 61l16 16M88 61 72 77" strokeWidth="2.5" />
      <path className="d" d="M80 56c0-8 6-10 12-10 0 8-4 11-12 10z" />
    </>
  ),
  dumbbell: at(
    80,
    60,
    <>
      <path className="k" d="M-54-5H54V5H-54z" />
      <rect className="w" x="-40" y="-30" width="14" height="60" rx="5" />
      <rect className="y" x="26" y="-30" width="14" height="60" rx="5" />
      <rect className="l" x="-54" y="-20" width="12" height="40" rx="5" />
      <rect className="l" x="42" y="-20" width="12" height="40" rx="5" />
    </>,
    -18,
  ),
  // ---- people, money and the rest ----
  rings: (
    <>
      <circle className="sd" cx="63" cy="64" r="29" strokeWidth="13" />
      <circle className="sd" cx="101" cy="64" r="29" strokeWidth="13" />
      <circle className="sw" cx="60" cy="61" r="29" strokeWidth="11" />
      <circle className="sy" cx="98" cy="61" r="29" strokeWidth="11" />
      <path className="sw" d="M66 32.6a29 29 0 0 1 21 20" strokeWidth="11" />
    </>
  ),
  blocks: (
    <>
      <path className="w" d="M30 62h42v42H30z" />
      <path className="m" d="M76 62h42v42H76z" />
      {at(54, 18, <path className="y" d="M0 0h42v42H0z" />, 7)}
      <path className="d" d="m51 71 13 24H38z" />
      <circle className="w" cx="97" cy="83" r="12" />
      <path className="k" d="M66 32h22v6H66zM64 45h16v6H64z" transform="rotate(7 75 40)" />
      <circle className="d" cx="133" cy="93" r="11" />
    </>
  ),
  schoolbag: (
    <>
      <path className="sd" d="M64 26c0-20 32-20 32 0" strokeWidth="6" />
      <path className="l" d="M46 24h68a12 12 0 0 1 12 12v68H34V36a12 12 0 0 1 12-12z" />
      <path className="w" d="M46 24h68a12 12 0 0 1 12 12v24c0 12-20 18-46 18s-46-6-46-18V36a12 12 0 0 1 12-12z" />
      <path className="k" d="M54 62h10v26H54zM96 62h10v26H96z" />
      <path className="y" d="M51 78h16v11H51zM93 78h16v11H93z" />
      <path className="m" d="M34 40h92v6H34z" />
    </>
  ),
  stroller: (
    <>
      <path className="sk" d="M124 52 138 26h12M52 74l44 24M100 74 56 98" strokeWidth="5" />
      <path className="w" d="M30 52h96c0 18-14 28-32 28H62c-18 0-32-10-32-28z" />
      <path className="m" d="M74 52V14C48 14 32 30 30 52z" />
      <path className="y" d="M80 52V36h34c8 0 12 6 12 16z" />
      <circle className="k" cx="54" cy="98" r="9" />
      <circle className="k" cx="100" cy="98" r="9" />
    </>
  ),
  twohomes: (
    <>
      <path className="d" d="M96 48h38v56H96z" />
      <path className="m" d="M115 28 88 50l5 6 22-18 22 18 5-6z" />
      <path className="w" d="M26 48h50v56H26z" />
      <path className="k" d="M51 18 14 48l6 8 31-25 31 25 6-8z" />
      <path className="l" d="M34 60h14v14H34z" />
      <path className="y" d="M54 60h14v14H54zM108 62h14v14h-14z" />
      <path className="d" d="M43 82h16v22H43z" />
    </>
  ),
  envelope: (
    <>
      <path className="d" d="M30 44h112v62H30z" />
      <path className="y" d="M38 20h84v44H38z" />
      <path className="k" d="M46 28h16v5H46zM98 28h16v5H98z" />
      <circle className="sk" cx="80" cy="40" r="10" strokeWidth="3.5" />
      <path className="w" d="M24 40h112v62H24z" />
      <path className="l" d="M24 40 80 78l56-38v10L80 90 24 50z" />
    </>
  ),
  solar: (
    <>
      <circle className="y" cx="128" cy="26" r="16" />
      <path className="w" d="M34 62h84v42H34z" />
      <path className="k" d="M40 24h72l18 40H22z" />
      <path className="m" d="M50 30h15l-6 13H44zM69 30h15v13H66zM88 30h15l6 13H88zM42 47h16l-5 12H37zM64 47h20v12H62zM88 47h22l6 12H89z" />
      <path className="l" d="M46 72h18v16H46z" />
      <path className="d" d="M82 74h18v30H82z" />
    </>
  ),
  oldhouse: (
    <>
      <path className="w" d="M34 46h92v50H34z" />
      <path className="k" d="M80 12 24 42v6h112v-6z" />
      <path className="l" d="M42 54h10v38H42zM64 54h10v38H64zM86 54h10v38H86zM108 54h10v38h-10z" />
      <circle className="y" cx="80" cy="34" r="7" />
      <path className="d" d="M26 94h108v10H26z" />
    </>
  ),
  armchair: (
    <>
      <path className="d" d="M42 94h8v10h-8zM110 94h8v10h-8z" />
      <rect className="l" x="44" y="16" width="72" height="66" rx="16" />
      <path className="w" d="M28 58a10 10 0 0 1 20 0v14h64V58a10 10 0 0 1 20 0v38H28z" />
      <rect className="y" x="62" y="44" width="36" height="28" rx="8" transform="rotate(-6 80 58)" />
    </>
  ),
  piggy: (
    <>
      <path className="d" d="M52 86h12v18H52zM92 86h12v18H92z" />
      <path className="w" d="M34 62c0-20 20-32 46-32 8 0 14 1 20 4l14-8v18c6 5 9 10 11 16h9v18h-12c-7 12-24 18-42 18-28 0-46-12-46-34z" />
      <path className="l" d="M106 32l8-6v16zM122 60h12v18h-8z" />
      <circle className="k" cx="110" cy="56" r="3.5" />
      <path className="k" d="M66 36h26v5H66z" />
      <circle className="y" cx="79" cy="20" r="13" />
      <path className="sw" d="M36 60c-10 2-14-6-8-10" strokeWidth="5" />
    </>
  ),
  safe: (
    <>
      <path className="k" d="M40 98h16v8H40zM104 98h16v8h-16z" />
      <rect className="w" x="28" y="14" width="104" height="86" rx="8" />
      <rect className="l" x="38" y="24" width="84" height="66" rx="4" />
      <circle className="d" cx="80" cy="57" r="22" />
      <circle className="y" cx="80" cy="57" r="13" />
      <path className="sk" d="M80 44v26M67 57h26" strokeWidth="4" />
      <path className="k" d="M118 34h9v14h-9zM118 66h9v14h-9z" />
    </>
  ),
  tin: (
    <>
      <circle className="y" cx="80" cy="20" r="14" />
      <path className="sk" d="M84 14a7 7 0 1 0 0 12M73 18h10M73 22h9" strokeWidth="2.5" />
      <path className="w" d="M46 40h68v64H46z" />
      <path className="d" d="M42 34h76v12H42z" />
      <path className="k" d="M64 37h32v5H64z" />
      <path className="m" d="M80 92C62 80 58 74 58 67c0-10 14-14 22-3 8-11 22-7 22 3 0 7-4 13-22 25z" />
    </>
  ),
  church: (
    <>
      <path className="k" d="M59 4h6v20h-6zM54 9h16v5H54z" />
      <path className="d" d="M62 20 40 48h44z" />
      <path className="w" d="M42 48h40v56H42zM82 66h44v38H82z" />
      <path className="d" d="M78 66 92 48h30l12 18z" />
      <path className="y" d="M55 66a7 7 0 0 1 14 0v14H55z" />
      <path className="l" d="M92 76h8v16h-8zM108 76h8v16h-8z" />
    </>
  ),
  chart: (
    <>
      <path className="w" d="M26 14h108v88H26z" />
      <path className="l" d="M38 74h14v18H38zM60 62h14v30H60zM82 50h14v42H82z" />
      <path className="y" d="M104 34h16v58h-16z" />
      <path className="sk" d="m36 60 24-14 20 4 34-28" strokeWidth="5" />
      <path className="k" d="m104 16 18-1-3 17z" />
    </>
  ),
  pie: (
    <>
      <circle className="w" cx="76" cy="62" r="44" />
      <path className="m" d="M76 62V18a44 44 0 0 0-38 66z" />
      <path className="d" d="m76 62-38 22a44 44 0 0 0 54 19z" />
      <path className="y" d="M86 52V8a44 44 0 0 1 42 30z" />
    </>
  ),
  percent: (
    <>
      <path className="w" d="M80 10c10 0 12 8 20 10s16-2 22 6-1 16 2 24 12 12 10 21-13 9-18 16-3 17-12 20-15-4-24-4-16 7-24 4-7-13-12-20-16-7-18-16 7-13 10-21-4-17 2-24 14-4 22-6 10-10 20-10z" />
      <path className="sk" d="M98 40 62 82" strokeWidth="7" />
      <circle className="y" cx="62" cy="46" r="11" />
      <circle className="y" cx="98" cy="76" r="11" />
    </>
  ),
  keys: (
    <>
      {at(
        52,
        38,
        <>
          <circle className="sw" cx="0" cy="0" r="17" strokeWidth="11" />
          <path className="w" d="M18-5h66V5H18zM60 5h10v13H60zM76 5h8v9h-8z" />
        </>,
        24,
      )}
      <path className="sk" d="M50 58c0 10 6 10 6 18" strokeWidth="3" />
      {at(38, 70, <path className="y" d="M10 0h26l10 10v22H0V10z" />)}
      <path className="k" d="M46 86h22v5H46zM46 94h14v4H46z" />
      <circle className="d" cx="61" cy="77" r="3" />
    </>
  ),
  shop: (
    <>
      <path className="w" d="M28 44h104v60H28z" />
      <path className="d" d="M36 58h46v32H36zM92 58h30v46H92z" />
      <path className="y" d="M44 66h20v16H44z" />
      <path className="m" d="M26 14h108l8 30H18z" />
      <path className="w" d="M44 14h16l-3 30H38zM76 14h16l3 30H76zM107 14h14l8 30h-16z" />
      <circle className="w" cx="98" cy="82" r="3" />
    </>
  ),
  tractor: (
    <>
      <path className="d" d="M10 100h140v5H10z" />
      <path className="sk" d="M116 52V26" strokeWidth="6" />
      <path className="w" d="M52 14h38l8 38h36v28H48z" />
      <path className="m" d="M60 22h24l7 30H56z" />
      <circle className="k" cx="50" cy="76" r="26" />
      <circle className="y" cx="50" cy="76" r="12" />
      <circle className="k" cx="122" cy="86" r="16" />
      <circle className="l" cx="122" cy="86" r="7" />
    </>
  ),
  tag: (
    <>
      <circle className="d" cx="64" cy="66" r="38" />
      <circle className="w" cx="62" cy="62" r="38" />
      <circle className="l" cx="62" cy="62" r="28" />
      <path className="sk" d="M62 42v20l14 10" strokeWidth="5" />
      <path className="sd" d="M92 44l14-8" strokeWidth="3" />
      {at(98, 26, <path className="y" d="M0 12 14 0h34v40H14L0 28z" />, 12)}
      <path className="k" d="M118 44h18v5h-18zM116 54h18v5h-18z" />
    </>
  ),
  globe: (
    <>
      <path className="k" d="M52 98h56v7H52z" />
      <path className="sd" d="M108 14a50 50 0 0 1-14 84" strokeWidth="6" />
      <circle className="w" cx="74" cy="54" r="40" />
      <path className="m" d="M48 30c12-10 26-12 32-6s-6 10-4 18-16 2-18 12-10 12-16 6-4-22 6-30zM84 58c10-4 22 0 20 10S92 88 86 84s-10-22-2-26z" />
      <circle className="y" cx="96" cy="36" r="7" />
    </>
  ),
  umbrella: (
    <>
      <path className="sk" d="M80 20v66a10 10 0 0 1-20 0" strokeWidth="6" />
      <path className="w" d="M22 64a58 50 0 0 1 116 0c-8-8-14-8-20 0-6-8-13-8-19 0-6-8-13-8-19 0-6-8-13-8-19 0-6-8-13-8-19 0-6-8-12-8-20 0z" />
      <path className="y" d="M61 64c1-26 8-42 19-50 11 8 18 24 19 50-6-8-13-8-19 0-6-8-13-8-19 0z" />
      <path className="k" d="M77 6h6v12h-6z" />
    </>
  ),
  whistle: (
    <>
      <path className="sk" d="M44 34C30 16 70 4 104 14s40 30 24 36" strokeWidth="4" />
      <path className="w" d="M62 44h72v22H98a32 32 0 1 1-36-22z" />
      <path className="d" d="M92 44h16v10H92z" />
      <circle className="l" cx="68" cy="74" r="17" />
      <circle className="y" cx="68" cy="78" r="9" />
      <path className="m" d="M122 44h12v22h-12z" />
    </>
  ),
  flower: (
    <>
      <path className="sd" d="M80 58v46M80 86c-14 0-20-8-20-16 12 0 20 6 20 16zM80 94c12 0 18-8 18-16-10 0-18 6-18 16z" strokeWidth="4" />
      {[0, 60, 120, 180, 240, 300].map((r) => (
        <ellipse key={r} className="w" cx="80" cy="20" rx="10" ry="16" transform={`rotate(${r} 80 38)`} />
      ))}
      <circle className="y" cx="80" cy="38" r="10" />
    </>
  ),
  loss: (
    <>
      <path className="w" d="M26 14h108v88H26z" />
      <path className="l" d="M36 88h88v5H36zM36 70h88v3H36zM36 52h88v3H36z" />
      <path className="sk" d="m38 28 26 18 16-8 32 34" strokeWidth="6" />
      <path className="k" d="M118 80 98 76l16-18z" />
      <circle className="y" cx="64" cy="46" r="8" />
    </>
  ),
  plane: (
    <>
      <path className="w" d="M18 62c10-6 22-6 34-6h70c14 0 22 6 22 11s-8 9-22 9H50C34 76 24 72 18 62z" />
      <path className="m" d="M20 60 14 34h12l18 24zM72 72h24L68 106H54z" />
      <path className="l" d="m76 58 16 0L70 28H58z" />
      <path className="d" d="M124 58c8 0 12 2 15 5h-16z" />
      <path className="sy" d="M56 65h50" strokeWidth="5" strokeDasharray="6 6" />
    </>
  ),
  calendar: (
    <>
      <path className="d" d="M36 26h96v80H36z" />
      <path className="w" d="M30 20h96v80H30z" />
      <path className="m" d="M30 20h96v20H30z" />
      <path className="k" d="M48 10h7v20h-7zM101 10h7v20h-7z" />
      <path className="l" d="M40 50h14v11H40zM60 50h14v11H60zM80 50h14v11H80zM100 50h14v11h-14zM40 67h14v11H40zM80 67h14v11H80zM100 67h14v11h-14zM40 84h14v9H40zM60 84h14v9H60z" />
      <path className="y" d="M58 65h18v15H58z" />
    </>
  ),
  stamp: (
    <>
      <path className="w" d="M24 66h100v38H24z" />
      <path className="l" d="M34 76h36v5H34zM34 87h26v5H34z" />
      <circle className="sy" cx="98" cy="86" r="11" strokeWidth="5" />
      <path className="k" d="M88 12a14 14 0 0 1 28 0c0 10-7 14-7 26H95c0-12-7-16-7-26z" transform="translate(0 4)" />
      <path className="d" d="M76 42h52v14H76z" />
      <path className="m" d="M80 56h44v6H80z" />
    </>
  ),
  night: (
    <>
      <path className="d" d="M28 14h104v52H28z" />
      <path className="y" d="M112 22a14 14 0 1 0 10 22 12 12 0 0 1-10-22z" />
      <path className="w" d="M44 26h3v3h-3zM66 40h3v3h-3zM80 22h3v3h-3zM52 50h3v3h-3z" />
      <path className="k" d="M18 50h7v54h-7zM135 72h7v32h-7z" />
      <path className="w" d="M25 72h112v22H25z" />
      <rect className="l" x="30" y="58" width="34" height="16" rx="6" />
      <path className="m" d="M70 66h66v16H70z" />
    </>
  ),
  train: (
    <>
      <path className="d" d="M10 100h140v5H10z" />
      <path className="w" d="M10 30h84c30 0 46 26 52 44 3 10-2 18-12 18H10z" />
      <path className="k" d="M98 40c18 2 28 12 34 26H98z" />
      <path className="d" d="M18 42h18v18H18zM42 42h18v18H42zM66 42h18v18H66z" />
      <path className="y" d="M10 72h135v7H10z" />
    </>
  ),
  wood: (
    <>
      <path className="m" d="M38 82h84v22H38zM52 58h62v22H52z" />
      <path className="l" d="M68 34h34v22H68z" />
      <circle className="w" cx="38" cy="93" r="11" />
      <circle className="w" cx="52" cy="69" r="11" />
      <circle className="y" cx="68" cy="45" r="11" />
      <path className="sd" d="M34 93h8M48 69h8M64 45h8" strokeWidth="3" />
      <path className="d" d="m126 22 14 34h-8l10 22h-32l10-22h-8z" />
    </>
  ),
  coins: (
    <>
      <path className="w" d="M28 90h44v13H28zM30 74h44v13H30zM84 90h44v13H84z" />
      <path className="l" d="M27 58h44v13H27z" />
      <path className="d" d="M36 94h4v6h-4zM44 94h4v6h-4zM38 78h4v6h-4zM46 78h4v6h-4zM35 62h4v6h-4zM43 62h4v6h-4zM92 94h4v6h-4zM100 94h4v6h-4z" />
      <circle className="y" cx="104" cy="48" r="28" />
      <path className="sk" d="M114 37a14 14 0 1 0 0 22M90 45h18M90 51h15" strokeWidth="4.5" />
    </>
  ),
  dinner: (
    <>
      <path className="d" d="M14 98h132v6H14z" />
      <path className="w" d="M34 24h34l-4 34a13 13 0 0 1-26 0zM48 68h6v24h-6zM38 90h26v8H38z" />
      <path className="y" d="M36 42h30l-2 16a13 13 0 0 1-26 0z" />
      <path className="w" d="M88 52h50v10H88z" />
      <path className="l" d="M92 62h42l-6 34H98z" />
      <path className="m" d="M96 40c6-12 28-12 34 0l4 12H92z" />
    </>
  ),
} satisfies Record<string, ReactNode>;

export type ThingName = keyof typeof THINGS;
export const THING_NAMES = Object.keys(THINGS) as ThingName[];

/** The shapes alone, to stand within a larger drawing. */
export const shapeOf = (name: ThingName): ReactNode => THINGS[name];

export function Thing({ name }: { name: ThingName }) {
  return (
    <span className="thing" aria-hidden="true">
      <svg viewBox="0 0 160 120" focusable="false">
        {THINGS[name]}
      </svg>
    </span>
  );
}
