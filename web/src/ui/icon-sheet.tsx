/** All icons in the sizes the app uses, and once large. Only for looking at: `pnpm dev`, then /icons.html. */
import { createRoot } from 'react-dom/client';
import '.';
import '../app.css';
import { Drawing } from './Icon';
import { ACTIONS, TOPICS } from './icons';

const all = Object.entries({ ...ACTIONS, ...TOPICS });

createRoot(document.getElementById('root') as HTMLElement).render(
  <ul style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(11rem, 1fr))', gap: '1rem', padding: '1.5rem' }}>
    {all.map(([name, glyph]) => (
      <li key={name} className="card" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', padding: '0.75rem' }}>
        <Drawing glyph={glyph} size={16} />
        <Drawing glyph={glyph} size={20} />
        <span style={{ zoom: 2 }}>
          <Drawing glyph={glyph} size={20} />
        </span>
        <span className="meta">{name}</span>
      </li>
    ))}
  </ul>,
);
