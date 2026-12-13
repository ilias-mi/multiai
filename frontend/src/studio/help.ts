/** What the Studio tells someone who has not built one of these before. */
import type { Kind } from '../api';

export const HELP: Record<Kind, { about: string; examples: string[] }> = {
  agents: {
    about: 'A team member with its own instructions. The coordinator hands it the tasks that match its description.',
    examples: ['A travel planner that suggests day trips', 'A proofreader that fixes grammar and explains each change'],
  },
  skills: {
    about: 'Reusable instructions, such as a style or a method. Tick it on an agent to use it.',
    examples: ['Sum up in five short bullet points', 'Explain things for a complete beginner'],
  },
  tools: {
    about: 'A small Python function an agent can call, for exact work like sums or looking something up.',
    examples: ['Convert between Celsius and Fahrenheit', 'Count the words in a text'],
  },
  mcp: {
    about: 'A connection to an outside MCP server. Its tools become available to the agents you tick it on.',
    examples: [],
  },
};

/** Turns what is typed into a valid name, so that spaces and capitals are not an error. */
export const slug = (text: string) => text.toLowerCase().replace(/[\s_]+/g, '-').replace(/[^a-z0-9-]/g, '').slice(0, 40);
