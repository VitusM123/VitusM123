// Apps, die über den Reiter „Apps“ erreichbar sind.
import type { ViewId } from './types';

export interface AppInfo {
  id: ViewId;
  label: string;
  icon: string;
  description: string;
  color: string;
}

export const APPS: AppInfo[] = [
  { id: 'activities', label: 'Aktivitäten', icon: '✦', color: '#E4572E',
    description: 'Veranstaltungen und Ausflüge in der Nähe' },
  { id: 'traffic', label: 'Verkehr', icon: '🚗', color: '#2E86AB',
    description: 'Fahrzeit und aktuelle Verkehrslage deiner Strecken' },
];
