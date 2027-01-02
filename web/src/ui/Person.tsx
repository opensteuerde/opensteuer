import type { ReactNode } from 'react';

/**
 * The people of the public site (docs/app/design.md, "People"): grown-ups from the waist up, each at work with the things of
 * that work. Flat shapes in the tones of the register tab like the things (Thing.tsx, same classes), skin and hair from the
 * tokens. Canvas 320 x 320; the body ends at the lower edge, so it has to stand on something. Decoration only.
 */

type Cloth = 'w' | 'l' | 'm' | 'd' | 'k' | 'y';
type Skin = 1 | 2 | 3 | 4;
type Hair = 'black' | 'brown' | 'blond' | 'grey' | 'red';
type Style = 'short' | 'quiff' | 'bob' | 'bun' | 'long' | 'curls' | 'tail' | 'bald' | 'scarf' | 'crop';

/** What lies behind the neck, and what lies over the forehead. */
const STYLES: Record<Style, [back: ReactNode, front: ReactNode]> = {
  short: [null, <path key="f" d="M122 84c-6-34 12-58 42-58 26 0 40 20 34 58l-7-6c0-14-4-22-10-26-14 6-32 6-46 2-4 6-6 14-6 24z" />],
  crop: [null, <path key="f" d="M123 86c-5-38 10-58 37-58s42 20 37 58l-6-8c0-16-10-28-31-28s-31 12-31 28z" />],
  quiff: [null, <path key="f" d="M123 84c-4-22 0-36 10-44 0-14 20-24 40-20 20 3 30 24 23 64l-6-8c0-12-4-20-10-24-16 4-34 2-46-4-4 8-5 18-5 28z" />],
  bob: [
    <path key="b" d="M160 24c-38 0-50 28-48 62 1 22-4 38-8 48 14 8 32 8 42 4h30c12 4 28 4 40-4-4-10-9-26-8-48 2-34-10-62-48-62z" />,
    <path key="f" d="M124 88c-4-30 8-56 38-56 26 0 38 22 34 56-12-6-26-18-32-32-10 16-24 28-40 32z" />,
  ],
  bun: [
    <circle key="b" cx="160" cy="25" r="18" />,
    <path key="f" d="M123 90c-6-40 12-60 37-60s43 20 37 60c-4-22-16-38-37-38s-33 16-37 38z" />,
  ],
  long: [
    <path key="b" d="M160 22c-38 0-50 28-48 64 2 40-10 66-14 104h42V120h40v70h42c-4-38-16-64-14-104 2-36-10-64-48-64z" />,
    <path key="f" d="M123 92c-5-36 9-62 37-62s42 26 37 62c-8-10-14-24-16-38-14 10-40 12-50 12-4 8-6 16-8 26z" />,
  ],
  curls: [
    <g key="b">
      {[[126, 48, 24], [150, 30, 25], [178, 32, 24], [198, 54, 23], [206, 82, 20], [114, 78, 21], [118, 106, 16], [204, 108, 16]].map(([x, y, r]) => (
        <circle key={`${x}`} cx={x} cy={y} r={r} />
      ))}
    </g>,
    <path key="f" d="M124 82c0-26 14-44 36-44s36 18 36 44c-6-4-10-10-12-16-6 4-12 4-18-2-6 6-14 6-20 2-4 8-12 14-22 16z" />,
  ],
  tail: [
    <path key="b" d="M186 40c34-8 48 22 42 56-3 20-2 32 6 44-26 4-40-14-38-44 1-20 0-38-10-56z" />,
    <path key="f" d="M123 88c-6-38 10-60 38-60s41 22 36 60c-4-18-12-30-24-38-14 14-32 18-44 20-3 6-5 12-6 18z" />,
  ],
  bald: [null, <path key="f" d="M122 98c-4-10-4-22 0-32 4 8 5 18 5 32zM198 98c4-10 4-22 0-32-4 8-5 18-5 32z" />],
  scarf: [null, null],
};

const Head = ({ skin, hair, style, glasses, beard, old, tilt = 0 }: { skin: Skin; hair: Hair; style: Style; glasses?: boolean; beard?: boolean; old?: boolean; tilt?: number }) => (
  <g transform={`rotate(${tilt} 160 140)`}>
    {style !== 'scarf' && (
      <>
        <circle className={`skin-${skin}`} cx="125" cy="92" r="9" />
        <circle className={`skin-${skin}`} cx="195" cy="92" r="9" />
      </>
    )}
    <path className={`skin-${skin}`} d="M126 70v28c0 26 15 43 34 43s34-17 34-43V70c0-24-14-36-34-36s-34 12-34 36z" />
    {beard && <path className={`hair-${hair}`} d="M126 88v12c0 28 15 46 34 46s34-18 34-46V88c-4 14-10 20-18 20-10-4-22-4-32 0-8 0-14-6-18-20z" />}
    <path className="shade" d="M161 90c-1 8-5 13-6 17 3 2 7 2 10 1-3-5-4-11-4-18z" />
    <circle className="k" cx="146" cy="91" r="3.6" />
    <circle className="k" cx="175" cy="91" r="3.6" />
    <path className={`hair-line-${hair}`} d="M139 80c4-4 9-4 13-1M169 79c4-3 9-3 13 1" strokeWidth="3.5" strokeLinecap="round" />
    <path className={beard ? 'sw' : 'sk'} d="M149 120c6 6 17 6 23 0" strokeWidth="3.5" strokeLinecap="round" />
    {old && <path className="shade-line" d="M137 104c3 3 6 3 9 2M176 106c3 1 6 1 9-2" strokeWidth="2.5" strokeLinecap="round" />}
    <g className={`hair-${hair}`}>{STYLES[style][1]}</g>
    {glasses && (
      <>
        <circle className="sk" cx="146" cy="92" r="12" strokeWidth="3.5" />
        <circle className="sk" cx="175" cy="92" r="12" strokeWidth="3.5" />
        <path className="sk" d="M158 90h5M134 90l-9-3M187 90l8-3" strokeWidth="3.5" />
      </>
    )}
  </g>
);

const BODY = 'M78 320V216c0-28 16-42 40-48l26-8c8 12 24 12 32 0l26 8c24 6 40 20 40 48v104z';

/** Neck and body; `open` is how deep the neckline goes. */
const Body = ({ skin, cloth, open = 14, children }: { skin: Skin; cloth: Cloth; open?: number; children?: ReactNode }) => (
  <>
    <path className={cloth} d={BODY} />
    <path className={`skin-${skin}`} d={`M145 122h30v36c0 6 4 8 6 9L160 ${166 + open}l-21-${open - 1}c2-1 6-3 6-9z`} />
    <path className="shade" d="M145 134c8 9 22 9 30 0v8c-8 12-22 12-30 0z" />
    {children}
  </>
);

/** A sleeve from the shoulder over the elbow to the wrist, then the hand; the shade keeps it apart from the body. */
const Arm = ({ d, hand, skin, cloth, bare }: { d: string; hand: [number, number]; skin: Skin; cloth: Cloth; bare?: string }) => (
  <>
    <path className="shade-line" d={d} strokeWidth="45" strokeLinejoin="round" />
    {bare && <path className={`skin-line-${skin}`} d={bare} strokeWidth="24" strokeLinecap="round" strokeLinejoin="round" />}
    <path className={`s${cloth}`} d={d} strokeWidth="38" strokeLinecap="round" strokeLinejoin="round" />
    <circle className={`skin-${skin}`} cx={hand[0]} cy={hand[1]} r="16" />
  </>
);

/** The other end of an arm that stays at the side. */
const LEFT = 'M100 208c-10 34-12 66-10 120';
const RIGHT = 'M220 208c10 34 12 66 10 120';

const PEOPLE = {
  /** With a pass around the neck and a laptop. */
  angestellte: (
    <>
      <g className="hair-brown">{STYLES.bob[0]}</g>
      <Body skin={1} cloth="w" open={24}>
        <path className="l" d="m139 166 21 26-14 14-18-34zM181 166l-21 26 14 14 18-34z" />
        <path className="sk" d="M136 170c4 30 12 46 22 60M184 170c-4 30-12 46-22 60" strokeWidth="4" />
        <path className="k" d="M142 228h36v44h-36z" />
        <path className="y" d="M147 237h26v14h-26z" />
        <path className="w" d="M147 256h26v4h-26zM147 263h16v3h-16z" />
      </Body>
      <Head skin={1} hair="brown" style="bob" tilt={-3} />
      <Arm skin={1} cloth="w" d="M98 210c-16 34-14 56 2 70" hand={[116, 288]} />
      <g transform="rotate(9 232 262)">
        <rect className="l" x="196" y="212" width="74" height="106" rx="7" />
        <rect className="k" x="190" y="208" width="74" height="106" rx="7" />
        <circle className="y" cx="227" cy="244" r="9" />
      </g>
      <Arm skin={1} cloth="w" d="M222 210c28 36 22 66-2 74" hand={[204, 292]} />
    </>
  ),
  /** In the train, one hand at the strap. */
  pendler: (
    <>
      <path className="d" d="M0 22h320v12H0z" />
      <path className="sk" d="M262 30v30" strokeWidth="8" />
      <path className="sy" d="M262 58l-20 34h40z" strokeWidth="9" strokeLinejoin="round" />
      <Body skin={3} cloth="d" open={18}>
        <path className="w" d="m139 166 21 20 21-20 8 8-29 40-29-40z" />
        <path className="sk" d="M160 214v106" strokeWidth="4" />
        <path className="sy" d="M112 172c6 40 4 90-2 148M208 172c-6 40-4 90 2 148" strokeWidth="15" />
      </Body>
      <Head skin={3} hair="black" style="crop" beard tilt={3} />
      <Arm skin={3} cloth="d" d="M222 208c26-10 40-34 40-76" hand={[262, 100]} />
      <Arm skin={3} cloth="d" d="M98 210c-18 36-12 58 14 66" hand={[130, 276]} />
      <rect className="k" x="116" y="228" width="34" height="58" rx="6" />
      <path className="l" d="M121 235h24v40h-24z" />
      <circle className="skin-3" cx="124" cy="284" r="9" />
    </>
  ),
  /** Hard hat, vest and a spanner. */
  'viel-unterwegs': (
    <>
      <Body skin={2} cloth="k" open={12}>
        <path className="y" d="M110 170l30-9c2 40-2 100-4 159H88V216c0-26 6-40 22-46zM210 170l-30-9c-2 40 2 100 4 159h48V216c0-26-6-40-22-46z" />
        <path className="w" d="M88 244h49v15H88zM183 244h49v15h-49zM88 280h48v15H88zM184 280h48v15h-48z" />
      </Body>
      <Head skin={2} hair="brown" style="crop" beard tilt={-2} />
      <g transform="rotate(-2 160 140)">
        <path className="w" d="M116 72c0-34 18-52 44-52s44 18 44 52z" />
        <path className="l" d="M150 16h20v40h-20z" />
        <path className="w" d="M106 68h108a5 5 0 0 1 0 12H106a5 5 0 0 1 0-12z" />
      </g>
      <Arm skin={2} cloth="k" d="M98 212c-16 30-14 54 0 72" hand={[114, 294]} />
      <path className="w" d="M238 150c-14-22-4-44 16-50l-2 24 14 10 20-12c4 20-10 38-30 38l14 122-20 4z" />
      <Arm skin={2} cloth="k" d="M222 212c24 22 34 26 38 14" hand={[254, 206]} />
    </>
  ),
  /** Hooded jumper, headphones, books under the arm. */
  'studium-ausbildung': (
    <>
      <g className="hair-black">{STYLES.curls[0]}</g>
      <Body skin={4} cloth="l" open={8}>
        <path className="w" d="M116 168c10 26 30 36 44 36s34-10 44-36l-22-8c-4 14-12 22-22 22s-18-8-22-22z" />
        <path className="sk" d="M146 200v40M174 200v34" strokeWidth="4" strokeLinecap="round" />
      </Body>
      <Head skin={4} hair="black" style="curls" tilt={4} />
      <path className="sk" d="M122 150c-4 22 76 22 76 0" strokeWidth="9" />
      <rect className="k" x="108" y="138" width="20" height="32" rx="9" />
      <rect className="k" x="192" y="138" width="20" height="32" rx="9" />
      <Arm skin={4} cloth="l" d={RIGHT} hand={[230, 340]} />
      <path className="k" d="M84 222h84v92H84z" transform="rotate(-7 126 268)" />
      <path className="y" d="M96 214h84v94H96z" transform="rotate(-7 138 260)" />
      <path className="k" d="M112 236h46v6h-46zM112 249h30v5h-30z" transform="rotate(-7 138 260)" />
      <Arm skin={4} cloth="l" d="M98 212c-20 40-12 76 26 84" hand={[146, 292]} />
    </>
  ),
  /** First day: suit, and a box with everything for the desk. */
  'erster-job': (
    <>
      <Body skin={2} cloth="d" open={6}>
        <path className="w" d="M138 165l22 18 22-18 4 2-16 120h-20l-16-120z" />
        <path className="y" d="M152 184h16l-4 14 8 62-12 16-12-16 8-62z" />
        <path className="m" d="M136 164l-16 10 6 32 14 4-6 14 20 62-16-120zM184 164l16 10-6 32-14 4 6 14-20 62 16-120z" />
      </Body>
      <Head skin={2} hair="black" style="quiff" tilt={-3} />
      <path className="sd" d="M204 226c0-24 4-34 10-44M204 222c-4-14-12-22-20-24M206 212c8-12 18-16 28-16" strokeWidth="6" strokeLinecap="round" />
      <path className="l" d="M214 186c-12-8-12-24-2-36 12 12 14 26 2 36zM188 202c-16 2-24-8-26-20 14-2 24 6 26 20zM228 200c2-14 14-20 28-18 0 12-12 22-28 18z" />
      <path className="w" d="M188 216h36l-5 30h-26z" />
      <path className="k" d="M104 210h40v36h-40z" />
      <path className="w" d="M110 216h28v24h-28z" />
      <path className="y" d="M82 240h156v80H82z" />
      <path className="k" d="M136 262h48v9h-48z" />
      <path className="shade" d="M82 240h156v9H82z" />
      <Arm skin={2} cloth="d" d="M94 214c-20 28-26 50-20 68" hand={[86, 292]} />
      <Arm skin={2} cloth="d" d="M226 214c20 28 26 50 20 68" hand={[234, 292]} />
    </>
  ),
  /** A parent with a child on the arm. */
  familien: (
    <>
      <g className="hair-red">{STYLES.long[0]}</g>
      <Body skin={1} cloth="w" open={18}>
        <path className="l" d="M78 236h164v13H78zM78 264h164v13H78zM78 292h164v13H78z" />
      </Body>
      <Head skin={1} hair="red" style="long" tilt={6} />
      <Arm skin={1} cloth="w" d={LEFT} hand={[90, 340]} />
      <g transform="translate(139 86) scale(.68)">
        <path className="sk" d="M116 300c-8 24-10 40-8 64M176 300c6 24 6 40 2 64" strokeWidth="34" strokeLinecap="round" />
        <path className="y" d="M84 250v-36c0-28 12-40 34-46l26-8c8 12 24 12 32 0l26 8c22 6 34 18 34 46v46c0 34-20 48-76 48s-76-14-76-48z" />
        <Head skin={1} hair="red" style="crop" tilt={-8} />
        <Arm skin={1} cloth="y" d="M98 214c-20 4-34 0-44-12" hand={[46, 192]} />
      </g>
      <Arm skin={1} cloth="w" d="M222 214c36 34 40 66-6 78" hand={[196, 292]} />
    </>
  ),
  /** A parent with a baby in the sling. */
  'elterngeld-kurzarbeit': (
    <>
      <Body skin={3} cloth="l" open={12} />
      <Head skin={3} hair="black" style="short" beard tilt={5} />
      <path className="sy" d="M118 172c30 40 70 60 110 72M204 172c-24 40-60 60-112 74" strokeWidth="20" />
      <path className="y" d="M102 236c16-20 96-20 116 0 8 40-10 76-58 76s-66-36-58-76z" />
      <circle className="skin-3" cx="160" cy="214" r="31" />
      <path className="w" d="M128 212c-2-26 14-38 32-38s34 12 32 38c-18-10-46-10-64 0z" />
      <path className="sk" d="M145 220c3 3 7 3 9 0M166 220c3 3 7 3 9 0M155 231c3 2 7 2 10 0" strokeWidth="3" strokeLinecap="round" />
      <path className="sk" d="M116 262c26 14 62 14 88 0" strokeWidth="3" opacity=".35" />
      <Arm skin={3} cloth="l" d="M98 212c-22 40-16 68 20 76" hand={[142, 290]} />
      <Arm skin={3} cloth="l" d="M222 212c22 34 18 54-8 62" hand={[192, 268]} />
    </>
  ),
  /** Apron, and the first coffee of the day over the counter. */
  'nebenjob-selbststaendig': (
    <>
      <g className="hair-blond">{STYLES.bun[0]}</g>
      <Body skin={1} cloth="w" open={10}>
        <path className="sk" d="M124 168l8 44M196 168l-8 44" strokeWidth="9" />
        <path className="k" d="M126 208h68v44h20v68H106v-68h20z" />
        <path className="m" d="M136 262h48v34h-48z" />
      </Body>
      <Head skin={1} hair="blond" style="bun" tilt={-4} />
      <Arm skin={1} cloth="w" d="M98 212c-20 26-18 46 2 58" hand={[116, 276]} />
      <Arm skin={1} cloth="w" d="M222 212c8 46 22 54 40 44" hand={[264, 236]} />
      <path className="y" d="M242 164h48l-6 66h-36z" />
      <path className="k" d="M238 153h56v13h-56z" />
      <path className="w" d="M245 182h42l-2 22h-38z" />
      <path className="sw" d="M258 140c-6-10 6-16 0-28M274 140c-6-10 6-16 0-28" strokeWidth="5" strokeLinecap="round" opacity=".7" />
      <path className="skin-line-1" d="M256 226h16M256 236h16M256 246h12" strokeWidth="9" strokeLinecap="round" />
    </>
  ),
  /** Hands over the keys. */
  vermieter: (
    <>
      <path className="d" d="M0 320V150l52-44 52 44v170zM216 320V120l52-44 52 44v200z" />
      <path className="y" d="M34 176h16v22H34zM286 150h16v22h-16z" />
      <path className="m" d="M58 176h16v22H58zM34 212h16v22H34zM262 150h16v22h-16zM286 186h16v22h-16z" />
      <Body skin={2} cloth="w" open={20}>
        <path className="l" d="m139 166 21 22-16 18-18-34zM181 166l-21 22 16 18 18-34z" />
        <path className="sl" d="M160 206v114" strokeWidth="4" />
      </Body>
      <Head skin={2} hair="grey" style="short" glasses old tilt={-3} />
      <Arm skin={2} cloth="w" d={LEFT} hand={[90, 340]} />
      <circle className="sk" cx="250" cy="236" r="13" strokeWidth="5" />
      <path className="y" d="M250 244a19 19 0 0 1 7 37v35h-12v-6h-10v-9h10v-7h-8v-8h8v-5a19 19 0 0 1 5-37zm0 12a7 7 0 1 0 0 14 7 7 0 0 0 0-14z" fillRule="evenodd" />
      <Arm skin={2} cloth="w" d="M222 212c10 20 20 20 26 4" hand={[250, 206]} />
    </>
  ),
  /** Watches a curve on the phone. */
  'krypto-aktien': (
    <>
      <path className="d" d="M10 320V250h34v70zM54 320V214h34v106zM232 320V170h34v150zM276 320V104h34v216z" />
      <path className="sy" d="M6 222l58-44 44 20M214 150l40-46 48-50" strokeWidth="8" strokeLinejoin="round" strokeLinecap="round" />
      <path className="y" d="M312 42l-6 34-26-24z" />
      <Body skin={4} cloth="k" open={10}>
        <path className="w" d="M138 165l22 16 22-16 5 7c-8 14-18 20-27 20s-19-6-27-20z" />
      </Body>
      <Head skin={4} hair="black" style="crop" glasses tilt={5} />
      <Arm skin={4} cloth="k" d="M98 212c-16 40-8 66 20 72" hand={[138, 284]} />
      <rect className="w" x="140" y="214" width="46" height="78" rx="8" />
      <path className="l" d="M147 223h32v56h-32z" />
      <path className="sk" d="M151 264l8-12 8 6 9-18" strokeWidth="4" strokeLinejoin="round" />
      <circle className="skin-4" cx="146" cy="290" r="10" />
      <Arm skin={4} cloth="k" d="M222 212c16 40 8 62-16 70" hand={[188, 280]} />
    </>
  ),
  /** Tunic, stethoscope and the chart of the ward. */
  pflegekraefte: (
    <>
      <g className="hair-black">{STYLES.tail[0]}</g>
      <Body skin={2} cloth="l" open={28}>
        <path className="w" d="M138 165l22 30 22-30 7 2-29 42-29-42z" />
        <path className="w" d="M184 236h36v6h-36z" />
        <path className="k" d="M194 222h5v20h-5z" />
        <path className="y" d="M204 220h5v22h-5z" />
        <path className="sk" d="M132 164c-8 30-4 54 8 68M188 164c6 20 4 38-6 48" strokeWidth="6" strokeLinecap="round" />
        <circle className="k" cx="142" cy="238" r="11" />
        <circle className="w" cx="142" cy="238" r="5" />
      </Body>
      <Head skin={2} hair="black" style="tail" tilt={-4} />
      <Arm skin={2} cloth="l" d="M222 212c6 16 9 28 10 40" bare="M232 252l2 80" hand={[234, 340]} />
      <path className="k" d="M60 222h72v92H60z" transform="rotate(-6 96 268)" />
      <path className="w" d="M66 232h60v76H66z" transform="rotate(-6 96 268)" />
      <path className="y" d="M82 216h28v14H82z" transform="rotate(-6 96 268)" />
      <path className="m" d="M74 246h42v5H74zM74 259h42v5H74zM74 272h26v5H74z" transform="rotate(-6 96 268)" />
      <Arm skin={2} cloth="l" d="M98 212c-10 14-16 24-18 34" bare="M80 250c-8 30 0 44 24 46" hand={[116, 296]} />
    </>
  ),
  /** In front of the board. */
  lehrkraefte: (
    <>
      <path className="w" d="M6 44h308v176H6z" />
      <path className="d" d="M14 52h292v160H14z" />
      <path className="sw" d="M36 86h44M36 108h30M248 176h34" strokeWidth="5" strokeLinecap="round" />
      <path className="sl" d="M246 128l26-38 26 38z" strokeWidth="5" strokeLinejoin="round" />
      <Body skin={3} cloth="y" open={14}>
        <path className="w" d="M139 166l21 14 21-14 3 1c4 50 2 100 0 153h-48c-2-53-4-103 0-153z" />
        <path className="k" d="M141 250h5v5h-5zM141 284h5v5h-5z" />
      </Body>
      <Head skin={3} hair="black" style="short" glasses tilt={-4} />
      <Arm skin={3} cloth="y" d="M98 212c-26 2-42-12-46-34" hand={[48, 158]} />
      <path className="w" d="M40 132l8-3 8 24-8 3z" />
      <path className="k" d="M190 240h62v76h-62z" transform="rotate(6 220 278)" />
      <path className="w" d="M198 240h54v68h-54z" transform="rotate(6 220 278)" />
      <path className="m" d="M208 254h34v6h-34zM208 268h22v5h-22z" transform="rotate(6 220 278)" />
      <Arm skin={3} cloth="y" d="M222 212c26 36 20 66-4 76" hand={[204, 292]} />
    </>
  ),
  /** Retired, with a cup and time. */
  rente: (
    <>
      <g className="hair-grey">{STYLES.bob[0]}</g>
      <Body skin={1} cloth="m" open={12}>
        <path className="w" d="M122 168c8 22 24 30 38 30s30-8 38-30l-17-6c-4 10-12 16-21 16s-17-6-21-16z" />
        <path className="l" d="M136 196h7v124h-7zM177 196h7v124h-7z" />
      </Body>
      <Head skin={1} hair="grey" style="bob" glasses old tilt={4} />
      <Arm skin={1} cloth="m" d={RIGHT} hand={[230, 340]} />
      <path className="y" d="M118 228h56v34c0 16-10 24-28 24s-28-8-28-24z" />
      <path className="sy" d="M174 238c20-2 20 26-2 26" strokeWidth="8" />
      <path className="sw" d="M136 216c-5-9 5-14 0-24M154 216c-5-9 5-14 0-24" strokeWidth="5" strokeLinecap="round" opacity=".7" />
      <Arm skin={1} cloth="m" d="M98 212c-22 34-20 54 8 62" hand={[124, 272]} />
    </>
  ),
  /** At the phone, for the page with help. */
  hilfe: (
    <>
      <path className="d" d="M114 30c60-22 106 6 100 60 0 34 2 56 6 72H100c8-20 8-44 6-70-2-28 0-50 8-62z" />
      <Body skin={2} cloth="w" open={6}>
        <path className="d" d="M112 160c14-16 82-16 96 0 4 16-6 30-20 36-18 8-40 8-56 0-14-6-24-20-20-36z" />
      </Body>
      <Head skin={2} hair="black" style="scarf" tilt={-3} />
      <g transform="rotate(-3 160 140)">
        <path className="m" d="M160 20c-38 0-50 26-46 66 2 28 12 52 30 66 10 6 22 6 32 0 18-14 28-38 30-66 4-40-8-66-46-66zm0 26c22 0 32 14 32 40 0 30-14 50-32 50s-32-20-32-50c0-26 10-40 32-40z" />
        <path className="sk" d="M112 92c-8-96 104-96 96 0" strokeWidth="8" />
        <rect className="y" x="98" y="80" width="22" height="36" rx="10" />
        <rect className="y" x="200" y="80" width="22" height="36" rx="10" />
        <path className="sk" d="M110 114c0 22 14 28 32 26" strokeWidth="5" strokeLinecap="round" />
        <circle className="k" cx="145" cy="139" r="6" />
      </g>
      <Arm skin={2} cloth="w" d={LEFT} hand={[90, 340]} />
      <Arm skin={2} cloth="w" d="M222 214c30 18 46 10 48-20" hand={[270, 176]} />
      <path className="skin-line-2" d="M259 172l-7-22M267 168l-2-26M276 168l4-25M283 174l10-19M262 184l-15-8" strokeWidth="8" strokeLinecap="round" />
    </>
  ),
} satisfies Record<string, ReactNode>;

export type PersonName = keyof typeof PEOPLE;
export const PERSON_NAMES = Object.keys(PEOPLE) as PersonName[];
export const isPerson = (name: string): name is PersonName => Object.hasOwn(PEOPLE, name);

/** `face` shows only the head, for a small round portrait. */
export const Person = ({ name, face }: { name: PersonName; face?: boolean }) => (
  <span className="person" data-face={face || undefined} aria-hidden="true">
    <svg viewBox={face ? '90 10 140 140' : '0 0 320 320'} focusable="false">
      {PEOPLE[name]}
    </svg>
  </span>
);
