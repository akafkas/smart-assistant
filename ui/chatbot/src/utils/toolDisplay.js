import { Mail, Search, Wrench } from 'lucide-react';

const MAX_QUERY_LENGTH = 80;

// Cuts after a whole word, unless there is only one very long word
const shorten = (text) =>
  text.length > MAX_QUERY_LENGTH
    ? `${text.slice(0, MAX_QUERY_LENGTH + 1).replace(/\s+\S*$/, '').slice(0, MAX_QUERY_LENGTH)}…`
    : text;

// Tools registered in agent/agent.py. "motion" is the icon's movement while running.
const TOOLS = {
  document_search: {
    icon: Search,
    motion: 'rotate',
    running: (query) => (query ? `Searching for “${shorten(query)}”` : 'Searching your documents'),
    completed: 'Search complete',
    failed: 'Search failed',
    cancelled: 'Search stopped',
  },
  send_email: {
    icon: Mail,
    motion: 'pulse',
    running: () => 'Sending email',
    completed: 'Email sent',
    failed: 'Email could not be sent',
    cancelled: 'Sending was interrupted',
  },
};

const OTHER_TOOL = {
  icon: Wrench,
  motion: 'pulse',
  running: () => 'Working on your request',
  completed: 'Completed',
  failed: 'Something went wrong',
  cancelled: 'Stopped',
};

export function toolDisplay({ name, status, query }) {
  const tool = Object.hasOwn(TOOLS, name) ? TOOLS[name] : OTHER_TOOL;
  return {
    icon: tool.icon,
    motion: tool.motion,
    label: status === 'running' ? tool.running(query) : tool[status],
  };
}
