### Task 6: Frontend Metadata and Conservative UX Updates

**Files:**
- Modify: `apps/web/src/pages/Chat.tsx`
- Modify: `apps/web/src/pages/Analytics.tsx`

**Interfaces:**
- Consumes: optional `MessageResponse.dok_level`, `dok_confidence`, `theme`, `trace_id`

- [ ] **Step 1: Update TypeScript types and message state**

In `Chat.tsx`, extend `Message`:

```ts
dokLevel?: number;
dokConfidence?: number;
theme?: string;
traceId?: string;
```

Extend `MessageResponse` with the matching snake_case response fields.

- [ ] **Step 2: Display metadata without disrupting chat**

When building `aiMessage`, map:

```ts
dokLevel: messageData.dok_level,
dokConfidence: messageData.dok_confidence,
theme: messageData.theme,
traceId: messageData.trace_id,
```

In assistant messages, add compact badges after sources and before timestamp:

```tsx
{message.type === "ai" && (message.dokLevel || message.traceId) && (
  <div className="mt-3 flex flex-wrap gap-1.5">
    {message.dokLevel && (
      <Badge variant="secondary" className="text-xs">
        DOK {message.dokLevel}
        {typeof message.dokConfidence === "number"
          ? ` (${Math.round(message.dokConfidence * 100)}%)`
          : ""}
      </Badge>
    )}
    {message.theme && (
      <Badge variant="outline" className="text-xs">
        {message.theme}
      </Badge>
    )}
    {message.traceId && (
      <Badge variant="outline" className="text-xs font-mono">
        {message.traceId.slice(0, 8)}
      </Badge>
    )}
  </div>
)}
```

- [ ] **Step 3: Improve responsiveness conservatively**

Keep existing layout, but replace message bubble `max-w-[80%]` with `max-w-[min(42rem,85%)]`, ensure long words break with `break-words`, and make sidebar history scroll independently.

- [ ] **Step 4: Analytics copy/layout cleanup**

In `Analytics.tsx`, update descriptive text to mention DOK only if new API data is later added; do not invent data client-side. Keep build passing and avoid removing charts.

- [ ] **Step 5: Run frontend build**

Run: `npm --prefix apps/web run build`

Expected: PASS.

- [ ] **Step 6: Commit**

Run:

```bash
git add apps/web/src/pages/Chat.tsx apps/web/src/pages/Analytics.tsx
git commit -m "feat: show dok metadata in chat ui"
```


