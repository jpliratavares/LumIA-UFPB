import { createApi } from './client';
import type { Subject, Conversation, ChatMessage } from './data';

export const isConnected = () => Boolean(sessionStorage.getItem('token'));
export const client = createApi(() => sessionStorage.getItem('token'));
const colors: Subject['color'][] = ['blue', 'violet', 'teal', 'amber'];
export const toSubjects = (subjects: string[]) => subjects.map((name, index) => ({
  id: name, name, color: colors[index % colors.length],
}));
export const getSubjects = async () => toSubjects((await client.json<{ subjects: string[] }>('/subjects')).subjects);
export const getConversations = () => client.json<Conversation[]>('/chats');
export const getChat = (id: string) => client.json<{ subject: string; messages: ChatMessage[] }>('/chat/' + encodeURIComponent(id));
export const createChat = async (subject: string) => (await client.json<{ chat_id: string }>('/chat', { subject })).chat_id;
export const postMessage = async (id: string, message: string) =>
  (await client.json<{ answer: string }>('/chat/' + encodeURIComponent(id) + '/message', { message })).answer;

export async function download(path: string, filename: string) {
  const response = await client.request(path);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
