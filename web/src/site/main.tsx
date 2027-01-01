import { startTransition } from 'react';
import { hydrateRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { trackInputModality } from '../ui';
import { StartPage } from './StartPage';
import '../app.css';
import './site.css';

trackInputModality();

// In small pieces, so that a slow phone can scroll and tap meanwhile.
startTransition(() => {
  hydrateRoot(
    document.getElementById('root') as HTMLElement,
    <BrowserRouter>
      <StartPage />
    </BrowserRouter>,
  );
});
