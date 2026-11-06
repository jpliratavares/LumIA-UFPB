export interface Subject {
  id: string;
  name: string;
  color: 'blue' | 'violet' | 'teal' | 'amber';
}

export interface Conversation {
  chat_id: string;
  subject: string;
  preview: string;
  updated_at: number;
  message_count: number;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

export function subjectLabel(name: string): string {
  return name.replaceAll('_', ' ');
}
