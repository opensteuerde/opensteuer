import { ApiError } from '../api';
import { request } from '../transport';
import type { Overview } from './types';

export async function fetchOverview(id: number): Promise<Overview> {
  const response = await request(`/assessments/${id}/overview`);
  if (!response.ok) throw new ApiError(response.status, response.statusText);
  return (await response.json()) as Overview;
}
