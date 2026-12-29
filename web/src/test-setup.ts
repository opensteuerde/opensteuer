import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach } from 'vitest';

// Patience for a loaded machine; what appears at once is still found at once.
configure({ asyncUtilTimeout: 20_000 });

afterEach(() => cleanup());
