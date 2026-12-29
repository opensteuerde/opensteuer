import type { ReactNode } from 'react';

/**
 * One large picture per area of life (docs/app/design.md, "Pictures"): an everyday thing in flat shapes, in the
 * tones of the register tab, with a single yellow part. Decoration only, the title always says the same in words.
 * Classes: w paper white, l light tone, m middle tone, d dark tone, k black, y yellow; s* the same as a line.
 */

/** A slip of paper with a few lines, one of them marked. */
function Slip({ x, y, r = 0, w = 96, h = 132 }: { x: number; y: number; r?: number; w?: number; h?: number }) {
  return (
    <g transform={`translate(${x} ${y}) rotate(${r})`}>
      <path className="d" d={`M7 7h${w}v${h}H7z`} />
      <path className="w" d={`M0 0h${w}v${h}H0z`} />
      <path className="m" d={`M14 18h${w * 0.45}v8H14zM14 38h${w - 28}v5H14zM14 52h${w - 40}v5H14z`} />
      <path className="y" d={`M14 72h${w - 28}v18H14z`} />
      <path className="k" d={`M${w - 44} 79h24v5h-24z`} />
    </g>
  );
}

const PICTURES: Record<string, ReactNode> = {
  // An identity card on another one.
  about: (
    <>
      <rect className="d" x="104" y="62" width="312" height="200" rx="18" transform="rotate(7 260 162)" />
      <g transform="rotate(-6 236 176)">
        <rect className="w" x="76" y="72" width="320" height="208" rx="18" />
        <path className="l" d="M94 72h284a18 18 0 0 1 18 18v24H76V90a18 18 0 0 1 18-18z" />
        <rect className="m" x="100" y="138" width="96" height="118" rx="8" />
        <circle className="w" cx="148" cy="180" r="22" />
        <path className="w" d="M108 256c2-30 18-44 40-44s38 14 40 44z" />
        <path className="y" d="M220 142h150v22H220z" />
        <path className="k" d="M228 150h84v6h-84z" />
        <path className="l" d="M220 180h110v8H220zM220 202h140v8H220zM220 224h80v8h-80z" />
      </g>
    </>
  ),
  // The tram to work and its ticket.
  job: (
    <>
      <path className="d" d="M-600 306h1680v14H-600z" />
      <path className="d" d="M240 0h6v40h-6zM196 26h94v8h-94z" />
      <path className="w" d="M168 36h150c32 0 52 20 56 52l22 218H90l22-218c4-32 24-52 56-52z" />
      <path className="y" d="M176 52h134v26H176z" />
      <path className="k" d="M190 61h56v8h-56zM256 61h38v8h-38z" />
      <path className="k" d="M136 96h214l12 104H124z" />
      <path className="m" d="M136 96h84l-44 104h-52zM250 96h30l-44 104h-30z" />
      <path className="l" d="M118 226h250l6 40H112z" />
      <circle className="w" cx="146" cy="246" r="13" />
      <circle className="w" cx="340" cy="246" r="13" />
      <path className="k" d="M150 288h186v18H150z" />
      <Slip x={378} y={150} r={10} w={84} h={122} />
    </>
  ),
  // A school bag with a letter in it.
  children: (
    <>
      <Slip x={266} y={14} r={9} w={92} h={130} />
      <path className="sd" d="M196 74c0-54 88-54 88 0" strokeWidth="14" />
      <path className="l" d="M136 70h208a28 28 0 0 1 28 28v222H108V98a28 28 0 0 1 28-28z" />
      <path className="d" d="M108 214h264v106H108z" />
      <path className="m" d="M130 226h220v94H130z" />
      <path className="w" d="M136 70h208a28 28 0 0 1 28 28v76c0 26-60 44-132 44s-132-18-132-44V98a28 28 0 0 1 28-28z" />
      <path className="l" d="M132 118h216v16H132z" />
      <path className="k" d="M166 188h26v66h-26zM288 188h26v66h-26z" />
      <path className="y" d="M160 226h38v26h-38zM282 226h38v26h-38z" />
    </>
  ),
  // Two rings.
  family: (
    <>
      <path className="d" d="M-600 292h1680v28H-600z" />
      <circle className="sd" cx="186" cy="184" r="92" strokeWidth="34" />
      <circle className="sd" cx="312" cy="184" r="92" strokeWidth="34" />
      <circle className="sw" cx="180" cy="178" r="92" strokeWidth="30" />
      <circle className="sy" cx="306" cy="178" r="92" strokeWidth="30" />
      <path className="sw" d="M204 89a92 92 0 0 1 65 65" strokeWidth="30" />
      <path className="sl" d="M112 142a76 76 0 0 1 44-36" strokeWidth="7" />
      <path className="sw" d="M352 112a80 80 0 0 1 30 38" strokeWidth="7" />
    </>
  ),
  // A house, a ladder and a light behind one window.
  home: (
    <>
      <path className="d" d="M104 150 224 50l156 118v152H104z" />
      <path className="w" d="M84 146 224 34l140 112v174H84z" />
      <path className="k" d="M224 12 54 148l14 18L224 42l156 124 14-18z" />
      <path className="m" d="M306 34h34v62l-34-28z" />
      <path className="l" d="M116 180h64v64h-64z" />
      <path className="y" d="M264 180h64v64h-64z" />
      <path className="sw" d="M296 180v64M264 212h64M148 180v64M116 212h64" strokeWidth="6" />
      <path className="m" d="M198 216h50v104h-50z" />
      <circle className="w" cx="238" cy="270" r="4" />
      <path className="sl" d="m372 320 40-236M412 320l40-236M382 284h40M390 238h40M398 192h40M405 146h40M412 104h40" strokeWidth="9" />
    </>
  ),
  // A medicine bottle, capsules and the prescription.
  health: (
    <>
      <Slip x={82} y={78} r={-8} w={136} h={190} />
      <path className="k" d="M250 44h112v44H250z" />
      <path className="sm" d="M272 50v32M294 50v32M316 50v32M338 50v32" strokeWidth="5" />
      <path className="l" d="M262 88h88v14c26 8 40 24 40 52v166H222V154c0-28 14-44 40-52z" />
      <path className="w" d="M222 172h168v96H222z" />
      <path className="m" d="M284 190h44v-0h0v60h-44z" />
      <path className="w" d="M301 198h10v14h14v14h-14v14h-10v-14h-14v-14h14z" />
      <g transform="rotate(-24 418 290)">
        <path className="y" d="M418 274h32a16 16 0 0 1 0 32h-32z" />
        <path className="w" d="M418 274h-32a16 16 0 0 0 0 32h32z" />
      </g>
    </>
  ),
  // An umbrella that keeps a paper dry.
  provision: (
    <>
      <path className="sd" d="M40 30 20 66M92 12 74 44M430 40l-18 34M462 104l-14 28M24 128l-12 22" strokeWidth="8" />
      <Slip x={262} y={176} r={7} w={96} h={136} />
      <path className="sk" d="M236 40v230a26 26 0 0 1-52 0" strokeWidth="12" />
      <path className="w" d="M60 190C66 94 142 34 236 34s170 60 176 156c-20-20-44-20-58 0-16-22-44-22-60 0-16-22-42-22-58 0-16-22-42-22-58 0-16-22-44-22-60 0-14-20-38-20-58 0z" />
      <path className="l" d="M118 190c6-84 54-146 118-156-34 34-56 88-58 156-16-22-44-22-60 0zM294 190c-2-68-24-122-58-156 64 10 112 72 118 156-16-22-44-22-60 0z" />
      <path className="k" d="M230 14h12v24h-12z" />
    </>
  ),
  // Coins.
  money: (
    <>
      {[
        [66, 3],
        [186, 6],
        [306, 4],
      ].map(([x, n]) =>
        Array.from({ length: n as number }, (_, i) => (
          <g key={`${x}-${i}`}>
            <rect className={i % 2 ? 'l' : 'w'} x={(x as number) + (i % 3) * 4} y={292 - i * 30} width="108" height="28" rx="6" />
            <path className={i % 2 ? 'm' : 'l'} d={`M${(x as number) + (i % 3) * 4 + 16} ${300 - i * 30}h6v12h-6zM${(x as number) + (i % 3) * 4 + 34} ${300 - i * 30}h6v12h-6zM${(x as number) + (i % 3) * 4 + 52} ${300 - i * 30}h6v12h-6zM${(x as number) + (i % 3) * 4 + 70} ${300 - i * 30}h6v12h-6zM${(x as number) + (i % 3) * 4 + 88} ${300 - i * 30}h6v12h-6z`} />
          </g>
        )),
      )}
      <circle className="d" cx="368" cy="136" r="66" />
      <circle className="y" cx="360" cy="130" r="66" />
      <circle className="sk" cx="360" cy="130" r="50" strokeWidth="4" />
      <path className="sk" d="M384 108a30 30 0 1 0 0 44M328 122h38M328 138h34" strokeWidth="9" />
    </>
  ),
  // A certificate in front of rising columns.
  capital: (
    <>
      <path className="d" d="M250 150h50v170h-50zM316 96h50v224h-50zM382 34h50v286h-50z" />
      <g transform="rotate(-5 200 190)">
        <path className="w" d="M52 92h296v196H52z" />
        <path className="sl" d="M68 108h264v164H68z" strokeWidth="6" />
        <path className="k" d="M130 134h140v12H130z" />
        <path className="l" d="M100 164h200v8H100zM100 184h160v8H100zM100 204h120v8H100z" />
        <path className="m" d="M100 240h84v5h-84z" />
        <path className="m" d="M262 232h22v62l-11-12-11 12zM284 232h22v62l-11-12-11 12z" />
        <circle className="y" cx="284" cy="226" r="30" />
        <circle className="sk" cx="284" cy="226" r="19" strokeWidth="4" />
      </g>
    </>
  ),
  // A key with its tag.
  rental: (
    <>
      <g transform="rotate(-32 200 170)">
        <circle className="sd" cx="136" cy="178" r="62" strokeWidth="36" />
        <path className="d" d="M196 164h236v32H196zM352 196h28v44h-28zM398 196h28v34h-28z" />
        <circle className="sw" cx="130" cy="170" r="62" strokeWidth="34" />
        <path className="w" d="M190 154h236v32H190zM346 186h28v44h-28zM392 186h28v34h-28z" />
        <path className="l" d="M206 164h204v6H206z" />
      </g>
      <path className="sk" d="M128 222c10 26 60 10 96 26" strokeWidth="6" />
      <g transform="translate(226 206) rotate(12)">
        <path className="y" d="M26 0h150v88H26L0 60V28z" />
        <circle className="d" cx="24" cy="44" r="9" />
        <path className="k" d="M56 26h92v10H56zM56 50h60v10H56z" />
      </g>
    </>
  ),
  // A barn, the fields and the sun.
  farm: (
    <>
      <circle className="y" cx="372" cy="92" r="54" />
      <path className="d" d="M-600 320v-50h400C-80 270 0 218 240 218s320 52 440 52h400v50z" />
      <path className="l" d="M296 132a34 34 0 0 1 68 0v132h-68z" />
      <path className="sm" d="M296 164h68M296 198h68M296 232h68" strokeWidth="5" />
      <path className="w" d="M84 132 112 72l80-38 80 38 28 60v134H84z" />
      <path className="k" d="M192 16 98 62l-32 74 18 8 28-66 80-38 80 38 28 66 18-8-32-74z" />
      <path className="m" d="M138 166h108v100H138z" />
      <path className="sw" d="M138 166h108v100H138zM138 166l108 100M246 166 138 266" strokeWidth="7" />
      <path className="l" d="M172 94h40v36h-40z" />
      <path className="sl" d="M40 320c40-30 70-40 110-46M150 320c20-26 36-36 54-46M330 320c-16-26-30-36-48-46M440 320c-40-30-72-40-112-46M240 320v-46" strokeWidth="7" />
    </>
  ),
  // A till with its receipt.
  business: (
    <>
      <path className="d" d="M154 0h104v150H154z" />
      <path className="w" d="M146 0h104v150H146z" />
      <path className="l" d="M162 14h50v7h-50zM162 34h72v5h-72zM162 50h60v5h-60zM162 66h72v5h-72z" />
      <path className="y" d="M162 86h72v20h-72z" />
      <path className="k" d="M200 93h26v6h-26z" />
      <path className="k" d="M130 122h136v12H130z" />
      <path className="l" d="M112 128h256l36 116H76z" />
      <path className="k" d="M286 58h112v54H286z" />
      <path className="m" d="M334 112h16v18h-16z" />
      <path className="y" d="M340 78h44v12h-44z" />
      {[0, 1, 2].map((row) =>
        [0, 1, 2, 3, 4].map((col) => (
          <rect key={`${row}-${col}`} className={row === 2 && col === 4 ? 'k' : 'w'} x={126 - row * 7 + col * (46 + row * 3)} y={150 + row * 30} width={34 + row * 2} height="20" rx="4" />
        )),
      )}
      <path className="w" d="M64 244h352v76H64z" />
      <path className="m" d="M64 244h352v8H64z" />
      <path className="k" d="M208 276h64v10h-64z" />
    </>
  ),
  // Files on a shelf.
  special: (
    <>
      <path className="d" d="M-600 304h1680v16H-600z" />
      {[
        [74, 'w', 0],
        [150, 'l', 0],
        [226, 'w', 0],
        [316, 'm', 11],
      ].map(([x, tone, r]) => (
        <g key={x as number} transform={`rotate(${r} ${(x as number) + 35} 304)`}>
          <rect className={tone as string} x={x as number} y="44" width="70" height="260" rx="5" />
          <rect className={x === 226 ? 'y' : tone === 'w' ? 'l' : 'w'} x={(x as number) + 13} y="72" width="44" height="96" />
          <path className="k" d={`M${(x as number) + 22} 88h26v7h-26zM${(x as number) + 22} 104h18v7h-18z`} />
          <circle className={tone === 'm' ? 'd' : 'k'} cx={(x as number) + 35} cy="252" r="15" />
          <circle className="d" cx={(x as number) + 35} cy="252" r="8" />
        </g>
      ))}
    </>
  ),
  // A suitcase with a tag.
  abroad: (
    <>
      <path className="d" d="M-600 306h1680v14H-600z" />
      <path className="sk" d="M188 78V22h104v56" strokeWidth="14" />
      <rect className="w" x="96" y="74" width="288" height="220" rx="28" />
      <path className="l" d="M140 74h30v220h-30zM310 74h30v220h-30z" />
      <path className="k" d="M128 294h40v14h-40zM312 294h40v14h-40z" />
      <circle className="m" cx="240" cy="188" r="46" />
      <path className="sw" d="M194 188h92M240 142c-28 26-28 66 0 92M240 142c28 26 28 66 0 92" strokeWidth="5" />
      <path className="sk" d="M288 60c30 0 46 10 58 32" strokeWidth="5" />
      <g transform="translate(330 86) rotate(16)">
        <path className="y" d="M0 18 18 0h50v104H0z" />
        <circle className="k" cx="34" cy="18" r="6" />
        <path className="k" d="M14 44h40v8H14zM14 62h28v8H14z" />
      </g>
    </>
  ),
};

/** The picture of an area; nothing for an area without one. */
export function Picture({ group }: { group: string }) {
  const shapes = PICTURES[group];
  return shapes ? (
    <div className="picture" aria-hidden="true">
      <svg viewBox="0 0 480 320" preserveAspectRatio="xMidYMax meet" focusable="false">
        {shapes}
      </svg>
    </div>
  ) : null;
}
