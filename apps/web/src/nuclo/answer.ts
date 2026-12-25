// Generated text only. Never interpret model output as HTML.
export function appendInline(parent: HTMLElement, text: string) {
  // Accept a split closing pair (* *) only inside an opened bold span.
  const tokens = /`([^`\n]+)`|\*\*(?=\S)((?:[^*`\n]|`[^`\n]+`)+?)\*[ \t]*\*/g;
  let offset = 0;
  for (const match of text.matchAll(tokens)) {
    const [full, code, bold] = match;
    if (match.index > offset) parent.appendChild(document.createTextNode(text.slice(offset, match.index)));
    const node = document.createElement(code === undefined ? 'strong' : 'code');
    if (code === undefined) appendInline(node, bold);
    else node.appendChild(document.createTextNode(code));
    parent.appendChild(node);
    offset = match.index + full.length;
  }
  if (offset < text.length) parent.appendChild(document.createTextNode(text.slice(offset)));
}

export function assistantMessage(content: string) {
  const answer = document.createElement('div');
  answer.className = 'answer';
  let block: 'ol' | 'ul' | 'p' | undefined;
  let current: HTMLElement | undefined;
  let fence: HTMLElement | undefined;
  for (const line of content.split(/\r?\n/)) {
    if (/^\s*```/.test(line)) {
      block = undefined;
      if (fence) fence = undefined;
      else fence = answer.appendChild(document.createElement('pre')).appendChild(document.createElement('code'));
      continue;
    }
    if (fence) {
      fence.appendChild(document.createTextNode((fence.childNodes.length ? '\n' : '') + line));
      continue;
    }
    if (!line.trim()) {
      block = undefined;
      continue;
    }
    const marker = /^\s*(?:[-*]|(\d{1,9})[.)])\s+/.exec(line);
    const type = !marker ? 'p' : marker[1] ? 'ol' : 'ul';
    if (!current || block !== type) {
      block = type;
      current = answer.appendChild(document.createElement(type));
      if (marker?.[1]) current.setAttribute('start', marker[1]);
    } else if (!marker) current.appendChild(document.createTextNode('\n'));
    const target = marker ? current.appendChild(document.createElement('li')) : current;
    appendInline(target, line.slice(marker?.[0].length ?? 0));
  }
  return answer;
}
