import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import { AccessGate } from './access/AccessGate';
import { App } from './App';
import { Crash } from './components/Crash';
import { DisclaimerGate } from './disclaimer/Disclaimer';
import { feelTaps } from './haptics';
import { IntroGate } from './intro/IntroGate';
import { queryDefaults } from './queries';
import { trackInputModality } from './ui';
import './app.css';

trackInputModality();
feelTaps();

const client = new QueryClient({ defaultOptions: { queries: queryDefaults } });

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <Crash>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <AccessGate>
            <IntroGate>
              <DisclaimerGate>
                <App />
              </DisclaimerGate>
            </IntroGate>
          </AccessGate>
        </BrowserRouter>
      </QueryClientProvider>
    </Crash>
  </StrictMode>,
);
