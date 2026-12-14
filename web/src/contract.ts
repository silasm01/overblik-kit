// The Overblik app contract, version 1 (mirrors overblik_kit/contract.py).

export const CONTRACT_VERSION = 1;

export type AppColor = 'green' | 'orange' | 'teal' | 'purple' | 'blue' | 'pink' | 'gray';
export type Provides = 'summary' | 'tools' | 'hass' | 'push';
export type Tone = 'neutral' | 'ok' | 'warn';

export interface Manifest {
  overblik: number;
  id: string;
  name: string;
  version: string;
  icon: string;
  color: AppColor;
  url: string;
  embed: boolean;
  provides: Provides[];
}

export type Block =
  | { type: 'headline'; text: string; sub?: string | null }
  | { type: 'stat'; value: string; unit?: string | null; text?: string | null }
  | { type: 'progress'; value: number; text?: string | null }
  | { type: 'ring'; done: number; total: number }
  | { type: 'rows'; rows: { time?: string | null; text: string }[] }
  | { type: 'badge'; text: string; tone: Tone }
  | { type: 'link'; path: string };

export interface Summary {
  overblik: number;
  app: string;
  blocks: Block[];
  updated: string;
}

export interface ToolSpec {
  name: string;
  description: string;
  write: boolean;
  input_schema: Record<string, unknown>;
}

export interface HassEntity {
  key: string;
  name: string;
  kind: 'sensor' | 'binary_sensor' | 'button';
  state: string | number | boolean | null;
  unit?: string | null;
  icon?: string | null;
  attributes: Record<string, unknown>;
}

export interface Notification {
  title: string;
  body?: string;
  path?: string;
  urgency?: 'low' | 'normal' | 'high';
  tag?: string | null;
}
