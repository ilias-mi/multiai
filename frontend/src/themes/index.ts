/** Every theme there is. The first one is used when the configured default does not exist. */
import type { Theme } from './types';
import { winter } from './winter';

const midnight: Theme = { id: 'midnight', label: 'Midnight' }; // The base colours in style.css.

export const THEMES: Theme[] = [winter, midnight];
