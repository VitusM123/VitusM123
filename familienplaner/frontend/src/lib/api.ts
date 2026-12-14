// Typisierter REST-Client für das Backend.
import type {
  AccountInfo, GoogleConfig, ActivitySearch, ActivitySearchResult, ActivitySourceInfo, ActivitySourceType,
  AddressSuggestion, AuthStatus, CalendarInfo, DisplayState, EventInput, EventOccurrence, FamilyMember, FamilyTable,
  RouteResult, SavedRoute, SavedRouteInput, ServerInfo, SyncStatus, Theme, TrafficConfig, UserSettings,
} from './types';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown, params?: Record<string, unknown>): Promise<T> {
  const url = new URL(path, window.location.origin);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value === undefined || value === null) continue;
    if (Array.isArray(value)) value.forEach((v) => url.searchParams.append(key, String(v)));
    else url.searchParams.set(key, String(value));
  }
  const res = await fetch(url, {
    method,
    credentials: 'same-origin',
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    } catch { /* keine JSON-Antwort */ }
    throw new ApiError(res.status, detail);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const api = {
  info: () => request<ServerInfo>('GET', '/api/info'),

  // Termine
  events: (start: string, end: string, members?: number[], calendars?: number[]) =>
    request<EventOccurrence[]>('GET', '/api/events', undefined, { start, end, members, calendars }),
  event: (id: number) => request<EventOccurrence>('GET', `/api/events/${id}`),
  createEvent: (data: EventInput) => request<EventOccurrence>('POST', '/api/events', data),
  updateEvent: (id: number, data: EventInput, occurrenceStart?: string) =>
    request<EventOccurrence>('PUT', `/api/events/${id}`, data, { occurrence_start: occurrenceStart }),
  deleteEvent: (id: number, occurrenceStart?: string) =>
    request<void>('DELETE', `/api/events/${id}`, undefined, { occurrence_start: occurrenceStart }),
  familyTable: (start: string, days = 7) => request<FamilyTable>('GET', '/api/family-table', undefined, { start, days }),

  // Kalender & Mitglieder
  calendars: () => request<CalendarInfo[]>('GET', '/api/calendars'),
  updateCalendar: (id: number, data: Partial<CalendarInfo>) => request<CalendarInfo>('PUT', `/api/calendars/${id}`, data),
  createCalendar: (data: { name: string; color?: string | null; member_ids?: number[] }) =>
    request<CalendarInfo>('POST', '/api/calendars', data),
  deleteCalendar: (id: number) => request<void>('DELETE', `/api/calendars/${id}`),
  members: () => request<FamilyMember[]>('GET', '/api/members'),
  createMember: (data: Pick<FamilyMember, 'name' | 'color'> & { avatar?: string | null }) =>
    request<FamilyMember>('POST', '/api/members', data),
  updateMember: (id: number, data: Partial<FamilyMember>) => request<FamilyMember>('PUT', `/api/members/${id}`, data),
  deleteMember: (id: number) => request<void>('DELETE', `/api/members/${id}`),
  reorderMembers: (ids: number[]) => request<FamilyMember[]>('PUT', '/api/members/order', ids),
  setMemberCalendars: (memberId: number, calendar_ids: number[]) =>
    request<{ calendar_ids: number[] }>('PUT', `/api/members/${memberId}/calendars`, { calendar_ids }),

  // Einstellungen & Themes
  themes: () => request<Theme[]>('GET', '/api/themes'),
  activeTheme: () => request<Theme>('GET', '/api/themes/active'),
  selectTheme: (theme: string) => request<UserSettings>('PUT', '/api/settings/theme', { theme }),
  settings: () => request<UserSettings>('GET', '/api/settings'),
  updateSettings: (data: Partial<UserSettings>) => request<UserSettings>('PUT', '/api/settings', data),

  // Display & Sync
  display: () => request<DisplayState>('GET', '/api/display'),
  setDisplay: (data: Partial<Pick<DisplayState, 'screen_on' | 'brightness'>>) =>
    request<DisplayState>('PUT', '/api/display', data),
  wake: () => request<DisplayState>('POST', '/api/display/wake'),
  syncStatus: () => request<SyncStatus>('GET', '/api/sync'),
  sync: () => request<SyncStatus>('POST', '/api/sync'),

  // Konten (Google/iCloud)
  accounts: () => request<AccountInfo[]>('GET', '/api/accounts'),
  deleteAccount: (id: number) => request<void>('DELETE', `/api/accounts/${id}`),
  syncAccount: (id: number) => request<SyncStatus>('POST', `/api/accounts/${id}/sync`),
  googleConfig: () => request<GoogleConfig>('GET', '/api/accounts/google/config'),
  setGoogleConfig: (client_id: string, client_secret: string) =>
    request<GoogleConfig>('PUT', '/api/accounts/google/config', { client_id, client_secret }),
  googleStart: () => request<{ auth_url: string; redirect_uri: string }>('POST', '/api/accounts/google/start'),
  googleComplete: (url: string) => request<AccountInfo>('POST', '/api/accounts/google/complete', { url }),
  icloudConnect: (apple_id: string, app_password: string, server_url?: string | null) =>
    request<AccountInfo>('POST', '/api/accounts/icloud', { apple_id, app_password, server_url: server_url || null }),

  // Freizeitaktivitäten
  searchActivities: (q: ActivitySearch) => request<ActivitySearchResult>('POST', '/api/activities/search', q),
  addActivity: (id: number, data: { calendar_id?: number | null; member_ids: number[] }) =>
    request<EventOccurrence>('POST', `/api/activities/${id}/add-to-calendar`, data),
  geocode: (address: string) =>
    request<{ lat: number; lon: number; label: string }>('POST', '/api/activities/geocode', { address }),
  activitySources: () => request<ActivitySourceInfo[]>('GET', '/api/activities/sources'),
  createActivitySource: (data: { type: ActivitySourceType; name: string; config: Record<string, string> }) =>
    request<ActivitySourceInfo>('POST', '/api/activities/sources', data),
  updateActivitySource: (id: number, data: { name?: string; enabled?: boolean; config?: Record<string, string> }) =>
    request<ActivitySourceInfo>('PUT', `/api/activities/sources/${id}`, data),
  deleteActivitySource: (id: number) => request<void>('DELETE', `/api/activities/sources/${id}`),
  testActivitySource: (data: { type: ActivitySourceType; name: string; config: Record<string, string> }) =>
    request<{ count: number; sample: { title: string; start: string; all_day: boolean; venue: string | null }[] }>(
      'POST', '/api/activities/sources/test', data),
  refreshActivities: () =>
    request<{ source_id: number; name: string; count: number; error: string | null }[]>('POST', '/api/activities/refresh'),

  // Adressvorschläge beim Tippen
  suggest: (q: string, limit = 6) => request<AddressSuggestion[]>('GET', '/api/geo/suggest', undefined, { q, limit }),

  // Verkehr
  route: (destination: string, origin?: string | null) =>
    request<RouteResult>('POST', '/api/traffic/route', { origin: origin || null, destination }),
  trafficConfig: () => request<TrafficConfig>('GET', '/api/traffic/config'),
  setTrafficKey: (api_key: string) => request<TrafficConfig>('PUT', '/api/traffic/config', { api_key }),
  savedRoutes: () => request<SavedRoute[]>('GET', '/api/traffic/routes'),
  createRoute: (data: SavedRouteInput) => request<SavedRoute>('POST', '/api/traffic/routes', data),
  updateRoute: (id: string, data: SavedRouteInput) => request<SavedRoute>('PUT', `/api/traffic/routes/${id}`, data),
  deleteRoute: (id: string) => request<void>('DELETE', `/api/traffic/routes/${id}`),

  // Admin-PIN
  authStatus: () => request<AuthStatus>('GET', '/api/auth/status'),
  setupPin: (pin: string) => request<AuthStatus>('POST', '/api/auth/setup', { pin }),
  login: (pin: string) => request<AuthStatus>('POST', '/api/auth/login', { pin }),
  logout: () => request<AuthStatus>('POST', '/api/auth/logout'),
  changePin: (current_pin: string, new_pin: string) =>
    request<AuthStatus>('POST', '/api/auth/change-pin', { current_pin, new_pin }),
};
