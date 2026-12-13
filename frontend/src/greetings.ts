/** What the empty chat asks. Picked from the chat's id: each new chat can differ, and one chat never flickers. */
const GREETINGS = [
  'What should the team do?',
  'What are we building today?',
  'What’s on your mind?',
  'Where do we start?',
  'What needs solving?',
  'Got a task for the team?',
  'What can we take off your plate?',
  'What shall we dig into?',
];

export const greeting = (chat: string) =>
  GREETINGS[[...chat].reduce((hash, c) => (hash * 31 + c.charCodeAt(0)) >>> 0, 0) % GREETINGS.length];
