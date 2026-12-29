import { hydrateRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { LandingPage } from '../landing/LandingPage';
import { trackInputModality } from '../ui';
import '../app.css';

trackInputModality();

hydrateRoot(
  document.getElementById('root') as HTMLElement,
  <BrowserRouter>
    <LandingPage soon />
  </BrowserRouter>,
);
