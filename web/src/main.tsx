import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { AccessGate } from './access/AccessGate';
import { App } from './App';
import { Crash } from './components/Crash';
import { DisclaimerGate } from './disclaimer/Disclaimer';
import { feelTaps } from './haptics';
import { trackInputModality } from './ui';
import './app.css';

trackInputModality();
feelTaps();

const client = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false } } });

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <Crash>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <AccessGate>
            <DisclaimerGate>
              <App />
            </DisclaimerGate>
          </AccessGate>
        </BrowserRouter>
      </QueryClientProvider>
    </Crash>
  </StrictMode>,
);
