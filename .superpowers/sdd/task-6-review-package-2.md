# Review Package Task 6 Re-review

## Base
7e2fd76

## Head
2689f97edc40d8ec06814f8022f259015dfef507

## Commits
2689f97 fix: render theme-only chat metadata
61fcab5 feat: show dok metadata in chat ui

## Stat
 apps/web/src/pages/Analytics.tsx |  6 +++---
 apps/web/src/pages/Chat.tsx      | 42 ++++++++++++++++++++++++++++++++++++----
 2 files changed, 41 insertions(+), 7 deletions(-)

## Diff
diff --git a/apps/web/src/pages/Analytics.tsx b/apps/web/src/pages/Analytics.tsx
index 26e2941..e9ee788 100644
--- a/apps/web/src/pages/Analytics.tsx
+++ b/apps/web/src/pages/Analytics.tsx
@@ -224,22 +224,22 @@ const Analytics = () => {
         weekStart: p.week_start,
         weekEnd: p.week_end,
         count: p.count,
         mostFrequentQuestion: p.most_frequent_question ?? "",
         mostFrequentCount: p.most_frequent_count ?? 0,
       })) ?? [],
     [current]
   );
 
   return (
-    <div className="min-h-screen bg-background p-6">
-      <div className="max-w-5xl mx-auto space-y-6">
+    <div className="min-h-screen bg-background p-4 sm:p-6">
+      <div className="w-full max-w-5xl mx-auto space-y-6">
         <div className="flex items-center justify-between">
           <Button
             variant="ghost"
             size="sm"
             onClick={() => navigate("/dashboard")}
             className="flex items-center gap-2"
           >
             <ArrowLeft className="h-4 w-4" />
             Voltar
           </Button>
@@ -287,21 +287,21 @@ const Analytics = () => {
             </CardContent>
           </Card>
         ) : (
           <div className="space-y-6">
             {/* Seletores: matéria e período */}
             <div className="flex flex-wrap items-center gap-4">
               {data.subjects.length > 1 && (
                 <div className="flex items-center gap-2">
                   <span className="text-sm font-medium">Matéria:</span>
                   <Select value={selectedSubject} onValueChange={setSelectedSubject}>
-                    <SelectTrigger className="w-[280px]">
+                    <SelectTrigger className="w-full sm:w-[280px]">
                       <SelectValue placeholder="Selecione uma matéria" />
                     </SelectTrigger>
                     <SelectContent>
                       {data.subjects.map((s) => (
                         <SelectItem key={s.subject} value={s.subject}>
                           {s.subject.replace(/_/g, " ")}
                         </SelectItem>
                       ))}
                     </SelectContent>
                   </Select>
diff --git a/apps/web/src/pages/Chat.tsx b/apps/web/src/pages/Chat.tsx
index 1f6cb73..62b7d00 100644
--- a/apps/web/src/pages/Chat.tsx
+++ b/apps/web/src/pages/Chat.tsx
@@ -18,20 +18,24 @@ import {
   Sparkles,
 } from "lucide-react";
 
 interface Message {
   id: number;
   type: "user" | "ai";
   content: string;
   timestamp: Date;
   sources?: string[];
   model?: string; // Qual modelo de IA gerou a resposta
+  dokLevel?: number;
+  dokConfidence?: number;
+  theme?: string;
+  traceId?: string;
 }
 
 interface Material {
   id: number;
   nome: string;
   tipo: string;
 }
 
 interface UploadedFile {
   nome?: string;
@@ -64,20 +68,24 @@ interface ChatSummary {
 
 interface MessageResponse {
   answer: string;
   hits: Array<{
     text: string;
     source: string;
     score: number;
   }>;
   log?: string;
   model?: string; // Qual modelo de IA gerou a resposta
+  dok_level?: number;
+  dok_confidence?: number;
+  theme?: string;
+  trace_id?: string;
 }
 
 const buildWelcomeMessage = (displaySubjectName: string): Message => ({
   id: 1,
   type: "ai",
   content: `Olá! Sou o LumIA, assistente de **${displaySubjectName}**. Posso te ajudar a entender os conceitos da disciplina, resolver exercícios e tirar dúvidas sobre os materiais enviados.\n\nComo posso te ajudar hoje?`,
   timestamp: new Date(),
 });
 
 const Chat = () => {
@@ -290,21 +298,25 @@ const Chat = () => {
 
       // Extrair fontes dos hits
       const sources = messageData.hits?.map(hit => hit.source) || [];
 
       const aiMessage: Message = {
         id: messages.length + 2,
         type: "ai",
         content: messageData.answer,
         timestamp: new Date(),
         sources: sources.length > 0 ? [...new Set(sources)] : undefined, // Remove duplicatas
-        model: messageData.model // Armazenar qual modelo foi usado
+        model: messageData.model, // Armazenar qual modelo foi usado
+        dokLevel: messageData.dok_level,
+        dokConfidence: messageData.dok_confidence,
+        theme: messageData.theme,
+        traceId: messageData.trace_id,
       };
 
       setMessages((prev) => [...prev, aiMessage]);
       await loadSubjectChats();
 
     } catch (error) {
       console.error("Erro ao enviar mensagem:", error);
 
       const errorMessage: Message = {
         id: messages.length + 2,
@@ -368,23 +380,23 @@ const Chat = () => {
                 <Sparkles className="h-3 w-3 mr-1" />
                 IA Ativa
               </>
             )}
           </Badge>
         </div>
       </header>
 
       <div className="flex-1 flex">
         {/* Sidebar de Materiais */}
-        <aside className="hidden lg:flex w-72 border-r border-border bg-card flex-col">
+        <aside className="hidden lg:flex w-72 border-r border-border bg-card flex-col overflow-hidden">
           {subjectChats.length > 0 && (
-            <div className="p-4 border-b border-border">
+            <div className="min-h-0 flex-1 overflow-y-auto p-4 border-b border-border">
               <h3 className="font-display font-semibold text-foreground">
                 Histórico desta matéria
               </h3>
               <div className="mt-3 space-y-2">
                 {subjectChats.map((chat) => (
                   <Link
                     key={chat.chat_id}
                     to={`/chat/${encodeURIComponent(chat.subject)}?chatId=${encodeURIComponent(chat.chat_id)}`}
                     className={`block rounded-md border p-3 transition-colors ${
                       chat.chat_id === existingChatId
@@ -504,21 +516,21 @@ const Chat = () => {
                         : "bg-ufpb-light-blue"
                     }`}
                   >
                     {message.type === "user" ? (
                       <User className="h-4 w-4 text-primary-foreground" />
                     ) : (
                       <Bot className="h-4 w-4 text-primary" />
                     )}
                   </div>
                   <div
-                    className={`max-w-[80%] rounded-2xl px-4 py-3 ${
+                    className={`max-w-[min(42rem,85%)] break-words rounded-2xl px-4 py-3 ${
                       message.type === "user"
                         ? "bg-primary text-primary-foreground rounded-tr-md"
                         : "bg-card border border-border rounded-tl-md shadow-sm"
                     }`}
                   >
                     {message.type === "ai" ? (
                       <MessageContent content={message.content} />
                     ) : (
                       <p className="text-sm whitespace-pre-wrap leading-relaxed">
                         {message.content}
@@ -536,20 +548,42 @@ const Chat = () => {
                               key={index}
                               variant="outline"
                               className="text-xs bg-muted/50"
                             >
                               {formatFileName(source)}
                             </Badge>
                           ))}
                         </div>
                       </div>
                     )}
+                    {message.type === "ai" && (message.dokLevel || message.theme || message.traceId) && (
+                      <div className="mt-3 flex flex-wrap gap-1.5">
+                        {message.dokLevel && (
+                          <Badge variant="secondary" className="text-xs">
+                            DOK {message.dokLevel}
+                            {typeof message.dokConfidence === "number"
+                              ? ` (${Math.round(message.dokConfidence * 100)}%)`
+                              : ""}
+                          </Badge>
+                        )}
+                        {message.theme && (
+                          <Badge variant="outline" className="text-xs">
+                            {message.theme}
+                          </Badge>
+                        )}
+                        {message.traceId && (
+                          <Badge variant="outline" className="text-xs font-mono">
+                            {message.traceId.slice(0, 8)}
+                          </Badge>
+                        )}
+                      </div>
+                    )}
                     <div className="flex items-center justify-between gap-2 mt-2">
                       <p
                         className={`text-xs ${
                           message.type === "user"
                             ? "text-primary-foreground/70"
                             : "text-muted-foreground"
                         }`}
                       >
                         {message.timestamp.toLocaleTimeString("pt-BR", {
                           hour: "2-digit",
