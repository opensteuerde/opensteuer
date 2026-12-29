// Batzi, the face of the help: a hamster head as a plain mark in the accent colour. He blinks and
// glances, nothing else.

export function Mascot({ size = 24 }: { size?: number }) {
  return (
    <svg className="batzi" viewBox="0 0 32 32" width={size} height={size} aria-hidden="true" focusable="false">
      <g className="batzi-head">
        <circle cx={8.2} cy={7.4} r={3.6} />
        <circle cx={23.8} cy={7.4} r={3.6} />
        <path d="M16 5.5c5.6 0 9.2 3.6 9.9 8.4 2.5 1.7 4.1 4.2 4.1 7.1 0 4.6-3.7 7.5-8.3 7.5H10.3C5.7 28.5 2 25.6 2 21c0-2.9 1.6-5.4 4.1-7.1.7-4.8 4.3-8.4 9.9-8.4z" />
      </g>
      <g className="batzi-eyes">
        <circle cx={11.2} cy={14.8} r={1.9} />
        <circle cx={20.8} cy={14.8} r={1.9} />
      </g>
      {/* Nose and the two front teeth. */}
      <path className="batzi-nose" d="M14 18.6h4l-2 2.2zM13.9 22.2h1.7v3.2h-1.7zM16.4 22.2h1.7v3.2h-1.7z" />
    </svg>
  );
}
