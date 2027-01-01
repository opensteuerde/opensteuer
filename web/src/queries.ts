// How every page asks for its data. What does not exist or is not allowed will not change by asking again, so the page
// says so at once; a server that is busy for a moment gets a second and third chance.

import { ApiError } from './api';

const isFinal = (error: unknown) => error instanceof ApiError && error.status < 500;

export const queryDefaults = {
  refetchOnWindowFocus: false,
  retry: (failures: number, error: unknown) => !isFinal(error) && failures < 2,
  retryDelay: (failures: number) => 400 * 2 ** failures,
};
