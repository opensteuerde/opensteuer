import { Navigate, Route, Routes } from 'react-router';
import { AboutPage } from './about/AboutPage';
import { SettingsPage } from './assistant/SettingsPage';
import { ConnectPage } from './connect/ConnectPage';
import { DashboardPage } from './dashboard/DashboardPage';
import { CONNECT_PATH, DEVICE_PATH, useEdition } from './edition';
import { FilingPage } from './filing/FilingPage';
import { CryptoPage } from './crypto/CryptoPage';
import { GlossaryPage } from './explain/GlossaryPage';
import { IntroPage } from './intro/IntroPage';
import { INTRO_PATH } from './intro/seen';
import { Home, Info } from './landing/Home';
import { Flow } from './pages/Flow';
import { FormPage } from './pages/FormPage';
import { PeoplePage } from './people/PeoplePage';
import { Start } from './pages/Start';
import { WhyPage } from './pages/WhyPage';
import { SavingsPage } from './savings/SavingsPage';
import { YearPage } from './year/YearPage';
import { PRIVACY_PATH } from './privacy/path';
import { PrivacyPage } from './privacy/PrivacyPage';
import { Shell } from './shell/Shell';
import { PrintPage as CarPrintPage } from './car/PrintPage';
import { PrintPage } from './trips/PrintPage';
import { UpdatesPage } from './updates/UpdatesPage';
import { VoiceMode } from './voice/mode';

export function App() {
  const edition = useEdition();
  return (
    <VoiceMode>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/info" element={<Info />} />
        <Route path={INTRO_PATH} element={<IntroPage />} />
        <Route element={<Shell />}>
          <Route path="/uebersicht" element={<DashboardPage />} />
          <Route path="/personen" element={<PeoplePage />} />
          <Route path="/start" element={<Start />} />
          <Route path="/ueber" element={<AboutPage />} />
          <Route path={PRIVACY_PATH} element={<PrivacyPage />} />
          <Route path="/begriffe" element={<GlossaryPage />} />
          <Route path="/assistent" element={<SettingsPage />} />
          <Route path={CONNECT_PATH} element={<ConnectPage />} />
          {edition ? <Route path={DEVICE_PATH} element={edition.device} /> : <Route path="/aktualisieren" element={<UpdatesPage />} />}
        </Route>
        <Route path="/fall/:id/reisen/:source" element={<PrintPage />} />
        <Route path="/fall/:id/firmenwagen/:source" element={<CarPrintPage />} />
        <Route path="/fall/:id" element={<Shell />}>
          <Route index element={<Navigate to="/uebersicht" replace />} />
          <Route path="jahr" element={<YearPage />} />
          <Route path="los" element={<Flow />} />
          <Route path="sparen" element={<SavingsPage />} />
          <Route path="krypto/:person" element={<CryptoPage />} />
          <Route path="formular" element={<FormPage />} />
          <Route path="abgeben" element={<FilingPage />} />
          <Route path="warum/:node" element={<WhyPage />} />
          <Route path="*" element={<Navigate to="/uebersicht" replace />} />
        </Route>
        <Route path="*" element={<Navigate to="/uebersicht" replace />} />
      </Routes>
    </VoiceMode>
  );
}
